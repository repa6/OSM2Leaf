/* ladowarki.c (wb_ladowarki.dll) - ekran "Ładowarki w pobliżu" na nawigacji QY7, bez HA i bez internetu.
 *
 * Katalog stacji \SystemSD\WBLAD.BIN robi kreator leafmod (EIPA + Elocity, narzedzia/ladowarki.py).
 * Pozycja: OBJ_GpsInfo_read z OBJDLL.dll (proces Navi.exe), szer./dł. w 1/512 sekundy kątowej
 * (sprawdzone w emulatorze: 50.0617° -> 92273725). Bez fixu GPS: ostatnia dobra pozycja z \SystemSD\WBLAD.POS.
 *
 * Dotyk (gdy ekran jest otwarty): przełączniki złączy na dole (zapamiętane w \SystemSD\WBLAD.CFG),
 * dotknięcie stacji otwiera jej szczegóły (złącza, ceny z katalogu), "Zamknij" chowa ekran. Dotyk idzie
 * z kepdrv do okna AUIAPP (Navi.exe); podmieniona procedura okna zatrzymuje go tylko przy otwartym ekranie.
 *
 * Przycisk jak w ekranie baterii: pierwsze naciśnięcie ładuje DLL i pokazuje ekran, kolejne przełączają
 * (podsłuch StateContext::EventHandler w ScreenStateCC). Zdarzenie przycisku innego ekranu na płaszczyźnie
 * P5 (np. baterii) chowa ten ekran, żeby dwa programy nie walczyły o tę samą płaszczyznę.
 * Kamera cofania ma pierwszeństwo. Ekran: płaszczyzna P5 (RGB565 800x480, dwa bufory) jak w leafspy.c.
 *
 * Parametry (WBn.TXT): zdarzenie przycisku, slot IAT EventHandler, kamera wł./wył., do 3 zdarzeń innych ekranów.
 * Log: \SystemSD\WBLAD.LOG.
 */
#include "ce.h"
#include "fonts.h"
typedef unsigned char u8; typedef signed int s32;
IMPORT(CreateThread); IMPORT(CloseHandle); IMPORT(Sleep); IMPORT(OutputDebugStringW); IMPORT(SetKMode);
IMPORT(GetTickCount); IMPORT(CreateFileW); IMPORT(WriteFile); IMPORT(SetFilePointer); IMPORT(GetLocalTime);
IMPORT(AllocPhysMem); IMPORT(VirtualProtect); IMPORT(VirtualAlloc); IMPORT(LoadLibraryW); IMPORT(GetProcAddressW);
IMPORT(ReadFile); IMPORT(GetFileSize); IMPORT(CreateEventW); IMPORT(EventModify); IMPORT(WaitForSingleObject);
IMPORT(CeSetThreadPriority); IMPORT(GetLastError); IMPORT(FindWindowW); IMPORT(SetWindowLongW); IMPORT(CallWindowProcW);

#include "selfcfg.h"

/* ---------------- stałe ---------------- */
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
static volatile u32 *IAT_EVENTHANDLER = (volatile u32 *)0x01cd81e4;   /* .181; inna wersja: 2. liczba w WBn.TXT */
static u32 EV_TOGGLE = 0x0871, EV_CAMON = 0x0068, EV_CAMOFF = 0x0067, EV_INNE[3], EV_MENU[3], g_tryb;
/* g_tryb bit 0: załadowany z autostartu (wblad.dll): nie pokazuj od razu, zdarzenie przycisku jest nasze
 * (nie idzie dalej do nawigacji), zdarzenia EV_MENU (fabryczne wyszukiwanie ładowarek) otwierają ten ekran */
#define NEVL 64
static volatile u32 g_evl[NEVL], g_evw;          /* ostatnie zdarzenia (do logu, rozpoznanie pozycji menu) */

#define C_BLACK 0x0000
#define C_TEXT  0xe73c
#define C_GREY  0x9d14
#define C_DIM   0x8c92
#define C_LINE  0x2945
#define C_CYAN  0x065f
#define C_GREEN 0x068d
#define C_AMBER 0xfd80
#define C_RED2  0xfb4c

/* katalog (format: narzedzia/ladowarki.py) */
#define K_CHADEMO 1
#define K_CCS 2
#define K_AC_GN 4
#define K_AC_T2 8
#define K_AC_T1 16
typedef struct { s32 lat, lon; u32 str; u16 kw_ccs; u8 kw_cha, kw_ac, mask, npts, src, flags; u16 c_ac, c_dc; u32 eipa_id; } rec_t;   /* 28 B */
#define BRAK_CENY 0xffff
static const u8 *g_kat; static u32 g_n, g_strlen, g_filtr, g_filtr0; static const rec_t *g_rec; static const char *g_str;
static char g_data[17];

/* ---------------- stan ---------------- */
static void *g_hinst;
static u32 g_started;
static volatile u32 g_cam, g_camhid, g_want, g_visible, g_ready, g_lastacc, g_ev, g_front, g_nshow, g_nhide;
static u32 orig_evh;
static u32 fn_gid, fn_gread;
static s32 g_lat, g_lon; static u32 g_fix, g_fixt, g_poszrodlo;   /* 0 brak, 1 GPS, 2 zapamiętana */
#define NBL 7
static int g_bl[NBL], g_bd[NBL], g_bk[NBL], g_nb;   /* indeks rekordu, odległość w 10 m, kierunek 0..7 */
static int g_widok, g_sel = -1;                       /* 0 lista, 1 szczegóły stacji g_sel */
static volatile u32 g_tap, g_tapx, g_tapy;
static u32 g_aui, g_auiold;
typedef struct { short x, y, w, h; u32 co; } strefa_t;   /* strefy dotyku z ostatniego rysowania */
#define NSTR 24
static strefa_t g_stref[NSTR]; static int g_nstr;
#define S_ZAMKNIJ 0x100
#define S_WROC 0x101
#define S_FILTR 0x200                                  /* + bit złącza */
#define S_STACJA 0x300                                 /* + wiersz */
static void strefa(int x, int y, int w, int h, u32 co) { if (g_nstr < NSTR) { strefa_t *z = &g_stref[g_nstr++]; z->x = x; z->y = y; z->w = w; z->h = h; z->co = co; } }

/* ---------------- drobne ---------------- */
static int whex(char *d, u32 v, int n) { const char *h = "0123456789abcdef"; for (int i = 0; i < n; i++) d[i] = h[(v >> (4 * (n - 1 - i))) & 15]; return n; }
static int wdec(char *d, int v) { char t[12]; int n = 0, neg = v < 0; if (neg) v = -v; do { t[n++] = '0' + v % 10; v /= 10; } while (v); int k = 0; if (neg) d[k++] = '-'; for (int i = 0; i < n; i++) d[k++] = t[n - 1 - i]; return k; }
static int scpy(char *d, const char *s) { int n = 0; while (s[n]) { d[n] = s[n]; n++; } return n; }
static void zmem(void *p, int n) { u8 *b = p; for (int i = 0; i < n; i++) b[i] = 0; }

static char lb[4096]; static int ll;
static void lflush(void)
{
    if (!ll) return;
    u32 f = CE(CreateFileW, U(L"\\SystemSD\\WBLAD.LOG"), 0x40000000, 1, 0, 4, 0x80, 0);
    if (f != 0xFFFFFFFF) { u32 wr; CE(SetFilePointer, f, 0, 0, 2); CE(WriteFile, f, U(lb), ll, U(&wr), 0); CE(CloseHandle, f); }
    ll = 0;
}
static void line(const char *s, int n)
{
    if (ll + n + 2 > (int)sizeof(lb)) lflush();
    for (int i = 0; i < n; i++) lb[ll++] = s[i];
    lb[ll++] = '\r'; lb[ll++] = '\n';
}

/* ---------------- katalog ---------------- */
static int wczytaj_katalog(void)
{
    u32 f = CE(CreateFileW, U(L"\\SystemSD\\WBLAD.BIN"), 0x80000000, 1, 0, 3, 0x80, 0);
    if (f == 0xFFFFFFFF) return -1;
    u32 sz = CE(GetFileSize, f, 0);
    if (sz < 64 || sz > 8 * 1024 * 1024) { CE(CloseHandle, f); return -2; }
    u8 *b = (u8 *)CE(VirtualAlloc, 0, (sz + 0xfff) & ~0xfffu, 0x1000, 0x04);   /* MEM_COMMIT, PAGE_READWRITE */
    if (!b) { CE(CloseHandle, f); return -3; }
    u32 rd = 0, tot = 0;
    while (tot < sz && CE(ReadFile, f, U(b + tot), sz - tot, U(&rd), 0) && rd) tot += rd;
    CE(CloseHandle, f);
    if (tot != sz || b[0] != 'W' || b[1] != 'B' || b[2] != 'L' || b[3] != 'D') return -4;
    const u32 *h = (const u32 *)b;
    if ((h[1] & 0xffff) != 3 || (h[1] >> 16) != sizeof(rec_t)) return -5;
    g_n = h[2]; u32 roff = h[3], soff = h[4]; g_strlen = h[5]; g_filtr = h[6];
    if (roff + g_n * sizeof(rec_t) > sz || soff + g_strlen > sz) return -6;
    for (int i = 0; i < 16; i++) g_data[i] = b[28 + i];
    g_data[16] = 0;
    g_kat = b; g_rec = (const rec_t *)(b + roff); g_str = (const char *)(b + soff);
    return 0;
}

/* ---------------- pozycja ---------------- */
static int czytaj_gps(void)
{
    if (!fn_gid || !fn_gread) return 0;
    u32 id = 0, g[12]; zmem(g, sizeof g);
    { u32 a[2] = { U(&id), 0 }; if (ce_call((void *)fn_gid, 2, a)) return 0; }
    { u32 a[2] = { id, U(g) }; if (ce_call((void *)fn_gread, 2, a)) return 0; }
    s32 la = (s32)g[2], lo = (s32)g[3];
    /* g[0]: stan (3 = pozycja z odbiornika w emulatorze); bez pozycji zera albo 0x7fffffff */
    if (!g[0] || la == 0 || la == 0x7fffffff || la < -165888000 || la > 165888000) return 0;
    g_lat = la; g_lon = lo; return 1;
}
static void zapisz_poz(void)
{
    u32 f = CE(CreateFileW, U(L"\\SystemSD\\WBLAD.POS"), 0x40000000, 0, 0, 2, 0x80, 0);
    if (f == 0xFFFFFFFF) return;
    s32 v[3] = { 0x534f5057, g_lat, g_lon }; u32 wr; CE(WriteFile, f, U(v), 12, U(&wr), 0); CE(CloseHandle, f);
}
static int wczytaj_poz(void)
{
    u32 f = CE(CreateFileW, U(L"\\SystemSD\\WBLAD.POS"), 0x80000000, 1, 0, 3, 0x80, 0);
    if (f == 0xFFFFFFFF) return 0;
    s32 v[3] = { 0 }; u32 rd = 0; CE(ReadFile, f, U(v), 12, U(&rd), 0); CE(CloseHandle, f);
    if (rd != 12 || v[0] != 0x534f5057) return 0;
    g_lat = v[1]; g_lon = v[2]; return 1;
}

/* cos(stopnie) * 4096 dla 0..90 */
static const u16 COS[91] = {
    4096,4095,4093,4090,4086,4080,4073,4065,4056,4045,4034,4021,4006,3991,3974,3956,3937,3917,3896,3873,
    3849,3824,3798,3770,3742,3712,3681,3650,3617,3582,3547,3511,3474,3435,3396,3355,3314,3271,3228,3183,
    3138,3091,3044,2996,2946,2896,2845,2793,2741,2687,2633,2578,2522,2465,2408,2349,2290,2231,2171,2110,
    2048,1986,1923,1860,1796,1731,1666,1600,1534,1468,1401,1334,1266,1198,1129,1060,991,921,852,782,
    711,641,570,499,428,357,286,214,143,71,0 };
static u32 isqrt(u32 v) { u32 r = 0, b = 1u << 30; while (b > v) b >>= 2; while (b) { if (v >= r + b) { v -= r + b; r = (r >> 1) + b; } else r >>= 1; b >>= 2; } return r; }

/* 1/512" szerokości = 30.87 m / 512 = 0.06030 m; jednostki 10 m: *603/100000 */
/* odległość (10 m) i kierunek 0..7 do rekordu; -1 gdy dalej niż ~150 km */
static int odl_od(const rec_t *r, s32 la, s32 lo, int *kier)
{
    int st = la / 1843200; if (st < 0) st = -st; if (st > 90) st = 90;
    s32 dy = r->lat - la, dx = r->lon - lo;
    if (dy > 2500000 || dy < -2500000 || dx > 4000000 || dx < -4000000) return -1;
    s32 y = dy * 603 / 100000, x = (s32)((dx / 16) * (s32)COS[st] / 256) * 603 / 100000;
    int ax = x < 0 ? -x : x, ay = y < 0 ? -y : y, o;
    if (ax * 128 < ay * 53) o = y >= 0 ? 0 : 4;
    else if (ay * 128 < ax * 53) o = x >= 0 ? 2 : 6;
    else o = y >= 0 ? (x >= 0 ? 1 : 7) : (x >= 0 ? 3 : 5);
    if (kier) *kier = o;
    return (int)isqrt((u32)(x * x + y * y));
}
static int odleglosc(const rec_t *r, int *kier) { return odl_od(r, g_lat, g_lon, kier); }
static void szukaj(void)
{
    g_nb = 0;
    if (!g_rec || !g_poszrodlo) return;
    for (u32 i = 0; i < g_n; i++) {
        const rec_t *r = &g_rec[i];
        if (g_filtr && !(r->mask & g_filtr)) continue;
        int o, di = odleglosc(r, &o);
        if (di < 0) continue;
        u32 d = di;
        int k = g_nb < NBL ? g_nb : NBL;
        if (k == NBL && d >= (u32)g_bd[NBL - 1]) continue;
        int j = k; if (j == NBL) j = NBL - 1;
        while (j > 0 && (u32)g_bd[j - 1] > d) { g_bd[j] = g_bd[j - 1]; g_bl[j] = g_bl[j - 1]; g_bk[j] = g_bk[j - 1]; j--; }
        g_bd[j] = d; g_bl[j] = i; g_bk[j] = o;
        if (g_nb < NBL) g_nb++;
    }
}

#include "ladowarki_siec.h"

/* ---------------- rysowanie ---------------- */
static volatile u16 *fb;
static u32 fbphys[2], cur;
static void fill(int x, int y, int w, int h, u16 c)
{
    if (x < 0) { w += x; x = 0; } if (y < 0) { h += y; y = 0; }
    if (x + w > W) w = W - x; if (y + h > H) h = H - y;
    for (int j = y; j < y + h; j++) { volatile u16 *p = fb + j * W + x; for (int i = 0; i < w; i++) p[i] = c; }
}
static void frame(int x, int y, int w, int h, int t, u16 c)
{ fill(x, y, w, t, c); fill(x, y + h - t, w, t, c); fill(x, y, t, h, c); fill(x + w - t, y, t, h, c); }
static u16 blend(u16 bg, u16 fg, int a)
{
    int rb = (bg >> 11) & 31, gb = (bg >> 5) & 63, bb = bg & 31;
    int rf = (fg >> 11) & 31, gf = (fg >> 5) & 63, bf = fg & 31;
    int r = (rb * (15 - a) + rf * a) / 15, g = (gb * (15 - a) + gf * a) / 15, b = (bb * (15 - a) + bf * a) / 15;
    return (r << 11) | (g << 5) | b;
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
static int glyph(const font_t *f, int x, int y, int cp, u16 fg, u16 bg)
{
    const glyph_t *g = findg(f, cp);
    if (!g) { g = findg(f, '?'); if (!g) return x; }
    const unsigned char *d = f->data + g->off;
    int k = 0;
    for (int j = 0; j < g->h; j++) {
        int yy = y + g->yo + j;
        for (int i = 0; i < g->w; i++, k++) {
            int a = (d[k >> 1] >> ((k & 1) * 4)) & 15;
            int xx = x + g->xo + i;
            if (!a || xx < 0 || xx >= W || yy < 0 || yy >= H) continue;
            fb[yy * W + xx] = a == 15 ? fg : blend(bg, fg, a);
        }
    }
    return x + g->adv;
}
/* tekst do szerokości maxw (0 = bez limitu); za długi kończy się "..." */
static int textw(const font_t *f, int x, int y, const char *s, int maxw, u16 fg)
{
    int x0 = x, kropki = 3 * gadv(f, '.');
    const char *p = s; int w = 0;
    while (*p) w += gadv(f, utf8(&p));
    int przytnij = maxw && w > maxw;
    while (*s) {
        const char *q = s; int cp = utf8(&q);
        if (przytnij && x - x0 + gadv(f, cp) > maxw - kropki) { for (int i = 0; i < 3; i++) x = glyph(f, x, y, '.', fg, C_BLACK); break; }
        x = glyph(f, x, y, cp, fg, C_BLACK); s = q;
    }
    return x;
}
static int text(const font_t *f, int x, int y, const char *s, u16 fg) { return textw(f, x, y, s, 0, fg); }
static int twidth(const font_t *f, const char *s) { int w = 0; while (*s) w += gadv(f, utf8(&s)); return w; }

static const char *KIER[8] = { "N", "NE", "E", "SE", "S", "SW", "W", "NW" };
static const char *NZ[5] = { "CHAdeMO", "CCS", "AC", "kabel T1", "kabel T2" };
static const u32 NZBIT[5] = { K_CHADEMO, K_CCS, K_AC_GN, K_AC_T1, K_AC_T2 };

static int zlacze(int x, int y, const char *nazwa, int kw, u16 c)
{
    char b[24]; int n = scpy(b, nazwa);
    if (kw) { b[n++] = ' '; n += wdec(b + n, kw); }
    b[n] = 0;
    int w = twidth(&f15, b) + 14;
    frame(x - w, y, w, 24, 1, c);
    text(&f15, x - w + 7, y + 3, b, c);
    return x - w - 6;
}
static int przycisk(int x, int y, int w, int h, const char *t, u16 c, u32 co)
{
    if (!w) w = twidth(&f20m, t) + 28;
    frame(x, y, w, h, 2, c);
    text(&f20m, x + (w - twidth(&f20m, t)) / 2, y + (h - 25) / 2, t, c);
    strefa(x - 4, y - 4, w + 8, h + 8, co);
    return x + w;
}
static int odl_txt(char *b, int d10)
{
    int n;
    if (d10 < 100) { n = wdec(b, d10 * 10); n += scpy(b + n, " m"); }
    else if (d10 < 1000) { n = wdec(b, d10 / 100); b[n++] = ','; n += wdec(b + n, (d10 % 100) / 10); n += scpy(b + n, " km"); }
    else { n = wdec(b, (d10 + 50) / 100); n += scpy(b + n, " km"); }
    b[n] = 0; return n;
}
static int cena_txt(char *b, u32 gr)          /* 197 -> "1,97" */
{
    int n = wdec(b, gr / 100); b[n++] = ','; b[n++] = '0' + (gr % 100) / 10; b[n++] = '0' + gr % 10; b[n] = 0; return n;
}
static int ceny_txt(char *b, const rec_t *r)  /* "AC 1,97 · DC 2,40 zł" albo "" */
{
    int n = 0;
    if (r->c_ac != BRAK_CENY) { n += scpy(b + n, "AC "); n += cena_txt(b + n, r->c_ac); }
    if (r->c_dc != BRAK_CENY) { if (n) n += scpy(b + n, " · "); n += scpy(b + n, "DC "); n += cena_txt(b + n, r->c_dc); }
    if (n) n += scpy(b + n, " zł");
    b[n] = 0; return n;
}
static void napisy(const rec_t *r, const char **nazwa, const char **oper, const char **adres)
{
    const char *s = (r->str < g_strlen) ? g_str + r->str : "";
    *nazwa = s; while (*s) s++; s++;
    *oper = s; while (*s) s++; s++;
    *adres = s;
}
static const char *ac_nazwa(u32 m)
{
    return (m & K_AC_GN) ? "AC" : (m & K_AC_T1) ? "AC kabel T1" : (m & K_AC_T2) ? "AC kabel T2" : 0;
}

static void naglowek(const char *tytul, u16 kolor)
{
    char b[64]; int n;
    int xz = W - 18 - 128;
    przycisk(xz, 8, 128, 38, "Zamknij", C_GREY, S_ZAMKNIJ);
    const char *p = g_poszrodlo == 1 ? "GPS" : g_poszrodlo == 2 ? "ostatnia pozycja" : "brak pozycji";
    n = scpy(b, p);
    u16 kol = g_poszrodlo == 1 ? C_GREY : C_AMBER;
    if (g_siec == 1 && CE0(GetTickCount) - g_siec_od > 90000) { n += scpy(b + n, " · modem nie odpowiada"); kol = C_AMBER; }
    else if (g_siec == 1) { n += scpy(b + n, " · pobieram stan..."); }
    else if (g_siec == 2) { n += scpy(b + n, " · stan z "); n += wdec(b + n, g_siec_hm / 60); b[n++] = ':'; b[n++] = '0' + g_siec_hm % 60 / 10; b[n++] = '0' + g_siec_hm % 10; }
    else if (g_siec == 3) { n += scpy(b + n, " · bez internetu"); }
    b[n] = 0;
    int wp = twidth(&f15, b);
    text(&f15, xz - 14 - wp, 18, b, kol);
    textw(&f22b, 18, 14, tytul, xz - 14 - wp - 20, kolor);
    fill(18, 52, W - 36, 1, C_LINE);
}

static void render_lista(void)
{
    char b[96], c[40]; int n;
    naglowek("ŁADOWARKI W POBLIŻU", C_CYAN);
    if (!g_rec) {
        text(&f20m, 18, 90, "Brak katalogu stacji na karcie (WBLAD.BIN).", C_RED2);
        text(&f15, 18, 124, "Zbuduj kartę kreatorem leafmod z funkcją \"Ładowarki w pobliżu\".", C_GREY);
    } else if (!g_poszrodlo) {
        text(&f20m, 18, 90, "Czekam na pozycję z GPS...", C_AMBER);
    } else if (!g_nb) {
        text(&f20m, 18, 90, g_filtr ? "Brak stacji z wybranymi złączami w promieniu ok. 150 km." : "Brak stacji w promieniu ok. 150 km.", C_AMBER);
    }
    for (int i = 0; i < g_nb; i++) {
        const rec_t *r = &g_rec[g_bl[i]];
        int y = 56 + i * 52;
        odl_txt(b, g_bd[i]);
        text(&f20m, 18, y + 3, b, C_TEXT);
        text(&f15, 18, y + 29, KIER[g_bk[i]], C_GREY);
        const char *nazwa, *oper, *adres; napisy(r, &nazwa, &oper, &adres);
        int xr = W - 18;
        u32 m = r->mask & (g_filtr ? g_filtr : 0xff);
        const char *ac = ac_nazwa(m);
        if (ac) xr = zlacze(xr, y + 4, ac, r->kw_ac, C_GREY);
        if (m & K_CCS) xr = zlacze(xr, y + 4, "CCS", r->kw_ccs, C_GREY);
        if (m & K_CHADEMO) xr = zlacze(xr, y + 4, "CHAdeMO", r->kw_cha, C_GREEN);
        int xl = 130;
        textw(&f20m, xl, y + 1, *nazwa ? nazwa : oper, xr - xl - 8, C_TEXT);
        int wc = ceny_txt(c, r) ? twidth(&f15, c) : 0;
        if (wc) text(&f15, W - 18 - wc, y + 29, c, C_TEXT);
        {   /* stan na żywo przed ceną */
            u8 sv = g_st ? g_st[g_bl[i]] : 0;
            static const char *SN[5] = { 0, "wolne", "brak wolnych", "zajęte", "nieczynna" };
            static const u16 SK[5] = { 0, C_GREEN, C_AMBER, C_AMBER, C_RED2 };
            if (sv && sv < 5) { int ws = twidth(&f15, SN[sv]); text(&f15, W - 18 - (wc ? wc + 14 : 0) - ws, y + 29, SN[sv], SK[sv]); wc += ws + 14; }
        }
        n = 0;
        if (*nazwa && *oper) { n = scpy(b, oper); n += scpy(b + n, " · "); }
        for (int k = 0; adres[k] && n < 90; k++) b[n++] = adres[k];
        b[n] = 0;
        textw(&f15, xl, y + 29, b, W - 18 - xl - (wc ? wc + 16 : 0), C_GREY);
        strefa(0, y, W, 52, S_STACJA + i);
        if (i < g_nb - 1) fill(18, y + 51, W - 36, 1, C_LINE);
    }
    /* przełączniki złączy */
    int x = 18;
    for (int i = 0; i < 5; i++) {
        int on = !g_filtr || (g_filtr & NZBIT[i]);
        x = przycisk(x, 426, 0, 42, NZ[i], on ? C_CYAN : C_DIM, S_FILTR + NZBIT[i]) + 10;
    }
    n = scpy(b, "katalog z "); n += scpy(b + n, g_data); b[n] = 0;
    text(&f13, W - 18 - twidth(&f13, b), 440, b, C_DIM);
}

static void render_stacja(void)
{
    char b[96], c[40]; int n;
    const rec_t *r = &g_rec[g_sel];
    const char *nazwa, *oper, *adres; napisy(r, &nazwa, &oper, &adres);
    naglowek(*nazwa ? nazwa : (*oper ? oper : "Stacja"), C_CYAN);
    int k = 0, d = g_poszrodlo ? odleglosc(r, &k) : -1;
    int y = 66;
    if (d >= 0) {
        n = odl_txt(b, d); n += scpy(b + n, "  "); n += scpy(b + n, KIER[k]); n += scpy(b + n, "  (w linii prostej)"); b[n] = 0;
        text(&f26m, 18, y, b, C_TEXT); y += 44;
    }
    if (*oper) { textw(&f20m, 18, y, oper, W - 36, C_TEXT); y += 30; }
    textw(&f20m, 18, y, adres, W - 36, C_GREY); y += 42;
    text(&f15, 18, y, "ZŁĄCZA", C_GREY); y += 24;
    if (r->mask & K_CHADEMO) { n = scpy(b, "CHAdeMO"); if (r->kw_cha) { n += scpy(b + n, "  "); n += wdec(b + n, r->kw_cha); n += scpy(b + n, " kW"); } b[n] = 0; text(&f20m, 18, y, b, C_GREEN); y += 28; }
    if (r->mask & K_CCS) { n = scpy(b, "CCS"); if (r->kw_ccs) { n += scpy(b + n, "  "); n += wdec(b + n, r->kw_ccs); n += scpy(b + n, " kW"); } b[n] = 0; text(&f20m, 18, y, b, C_TEXT); y += 28; }
    if (r->mask & (K_AC_GN | K_AC_T1 | K_AC_T2)) {
        n = scpy(b, "AC");
        if (r->kw_ac) { n += scpy(b + n, "  "); n += wdec(b + n, r->kw_ac); n += scpy(b + n, " kW"); }
        b[n] = 0;
        text(&f20m, 18, y, b, C_TEXT);
        n = 0;
        int p = 0;
        if (r->mask & K_AC_GN) { n += scpy(b + n, "gniazdo Type 2"); p = 1; }
        if (r->mask & K_AC_T1) { if (p) n += scpy(b + n, ", "); n += scpy(b + n, "kabel Type 1"); p = 1; }
        if (r->mask & K_AC_T2) { if (p) n += scpy(b + n, ", "); n += scpy(b + n, "kabel Type 2"); }
        b[n] = 0;
        text(&f15, 18 + twidth(&f20m, "AC  000 kW") + 12, y + 6, b, C_GREY); y += 28;
    }
    if (r->npts) { n = scpy(b, "punktów ładowania: "); n += wdec(b + n, r->npts); if (r->flags & 1) n += scpy(b + n, " · terminal płatniczy"); b[n] = 0; text(&f15, 18, y + 2, b, C_GREY); y += 26; }
    else if (r->flags & 1) { text(&f15, 18, y + 2, "terminal płatniczy", C_GREY); y += 26; }
    y += 10;
    text(&f15, 18, y, "CENY Z KATALOGU", C_GREY); y += 24;
    if (ceny_txt(c, r)) {
        n = scpy(b, c); n += scpy(b + n, "/kWh"); b[n] = 0;
        text(&f20m, 18, y, b, C_TEXT);
        n = scpy(b, "z katalogu z "); n += scpy(b + n, g_data); b[n] = 0;
        text(&f15, 18, y + 28, b, C_DIM);
    } else text(&f20m, 18, y, "operator nie podał cen", C_DIM);
    {   /* stan na żywo: z listy (EIPA/Elocity) i ze szczegółów EIPA */
        int x = 420, yy = 186;
        text(&f15, x, yy, "NA ŻYWO", C_GREY); yy += 24;
        u8 sv = g_st ? g_st[g_sel] : 0;
        if (g_szsel == g_sel && g_szstan == 1) text(&f20m, x, yy, "pobieram...", C_DIM);
        else if (g_szsel == g_sel && g_szstan == 2) {
            n = 0;
            if (g_szw || g_szz) { n = wdec(b, g_szw); n += scpy(b + n, " wolne · "); n += wdec(b + n, g_szz); n += scpy(b + n, " zajęte"); }
            else n = scpy(b, "operator nie podaje stanu");
            b[n] = 0; text(&f20m, x, yy, b, g_szw ? C_GREEN : (g_szz ? C_AMBER : C_DIM)); yy += 28;
            n = 0;
            if (g_szac != BRAK_CENY) { n += scpy(b + n, "AC "); n += cena_txt(b + n, g_szac); }
            if (g_szdc != BRAK_CENY) { if (n) n += scpy(b + n, " · "); n += scpy(b + n, "DC "); n += cena_txt(b + n, g_szdc); }
            if (n) { n += scpy(b + n, " zł/kWh"); b[n] = 0; text(&f20m, x, yy, b, C_TEXT); yy += 28; }
            n = scpy(b, "EIPA, "); n += wdec(b + n, g_szhm / 60); b[n++] = ':'; b[n++] = '0' + g_szhm % 60 / 10; b[n++] = '0' + g_szhm % 10; b[n] = 0;
            text(&f15, x, yy + 2, b, C_DIM);
        } else if (sv) {
            static const char *SN[5] = { 0, "co najmniej jeden wolny", "brak wolnych (EIPA)", "wszystkie zajęte", "nieczynna" };
            text(&f20m, x, yy, SN[sv], sv == 1 ? C_GREEN : sv == 4 ? C_RED2 : C_AMBER);
        } else if (g_szsel == g_sel && g_szstan == 3) text(&f20m, x, yy, "bez internetu", C_AMBER);
        else text(&f20m, x, yy, g_siec == 2 ? "brak danych" : "—", C_DIM);
    }
    przycisk(18, 426, 180, 42, "Wróć", C_CYAN, S_WROC);
}

static void render(void)
{
    fill(0, 0, W, H, C_BLACK);
    g_nstr = 0;
    if (g_widok == 1 && g_sel >= 0 && g_rec) render_stacja(); else { g_widok = 0; render_lista(); }
}

static void zapisz_filtr(void)
{
    u32 f = CE(CreateFileW, U(L"\\SystemSD\\WBLAD.CFG"), 0x40000000, 0, 0, 2, 0x80, 0);
    if (f == 0xFFFFFFFF) return;
    u32 v[2] = { 0x464c4257, g_filtr }, wr; CE(WriteFile, f, U(v), 8, U(&wr), 0); CE(CloseHandle, f);
}
static void wczytaj_filtr(void)
{
    u32 f = CE(CreateFileW, U(L"\\SystemSD\\WBLAD.CFG"), 0x80000000, 1, 0, 3, 0x80, 0);
    if (f == 0xFFFFFFFF) return;
    u32 v[2] = { 0 }, rd = 0; CE(ReadFile, f, U(v), 8, U(&rd), 0); CE(CloseHandle, f);
    if (rd == 8 && v[0] == 0x464c4257) g_filtr = v[1] & 0x1f;
}

/* dotknięcie (x, y) -> akcja; zwraca 1 gdy trzeba przerysować */
static int dotyk(int x, int y)
{
    for (int i = 0; i < g_nstr; i++) {
        strefa_t *z = &g_stref[i];
        if (x < z->x || y < z->y || x >= z->x + z->w || y >= z->y + z->h) continue;
        u32 co = z->co;
        if (co == S_ZAMKNIJ) { g_want = 0; g_widok = 0; return 0; }
        if (co == S_WROC) { g_widok = 0; return 1; }
        if (co >= S_FILTR && co < S_FILTR + 0x100) {
            u32 bit = co - S_FILTR;
            if (!g_filtr) g_filtr = 0x1f;               /* "wszystkie": pierwszy dotyk wyłącza wskazane */
            g_filtr ^= bit;
            if (!g_filtr || g_filtr == 0x1f) g_filtr = 0;
            zapisz_filtr(); szukaj(); return 1;
        }
        if (co >= S_STACJA && co < S_STACJA + NBL && (int)(co - S_STACJA) < g_nb) {
            g_sel = g_bl[co - S_STACJA]; g_widok = 1;
            if (g_rec[g_sel].eipa_id && (g_szsel != g_sel || g_szstan != 2)) { g_szsel = g_sel; g_szstan = 1; g_chce_szcz = 1; }
            return 1;
        }
    }
    return 0;
}

/* procedura okna AUIAPP (Navi): przy otwartym ekranie dotyk jest nasz */
static u32 aui_hook(u32 hwnd, u32 msg, u32 wp, u32 lp)
{
    if (g_visible && msg >= 0x200 && msg <= 0x202) {
        if (msg == 0x201) { g_tapx = lp & 0xffff; g_tapy = lp >> 16; g_tap = 1; if (g_ev) CE(EventModify, g_ev, 3); }
        return 0;
    }
    return CE(CallWindowProcW, g_auiold, hwnd, msg, wp, lp);
}

/* ---------------- płaszczyzna (jak leafspy.c) ---------------- */
static u32 s8[NSAVE], sdptsr;
static volatile u32 mydppr, navdppr;
static u32 strip_me(u32 v)
{
    u32 o = 0; int k = 0;
    for (int i = 0; i < 8; i++) { u32 nb = (v >> (i * 4)) & 0xf; if (nb == MYNIB) continue; o |= nb << (k * 4); k++; }
    return o;
}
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
    navdppr = strip_me(R(DPPR));
    sdptsr = R(DPTSR);
    PL(MYPL, 0x20) = g_front;
    plane_regs(g_front);
    R(DPTSR) = sdptsr & ~(1u << (MYPL - 1));
    mydppr = with_me(navdppr);
    R(DPPR) = mydppr;
}
static void plane_hide(void)
{
    R(DPPR) = navdppr;
    R(DPTSR) = sdptsr;
    for (int i = NSAVE - 1; i >= 0; i--) PL(MYPL, i * 4) = s8[i];
}
static u32 keeper(void *arg)
{
    CE(SetKMode, 1);
    for (;;) {
        if (g_want != g_visible) {
            if (g_want) { plane_show(); g_visible = 1; g_nshow++; }
            else { g_visible = 0; plane_hide(); g_nhide++; }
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

/* ---------------- przycisk ---------------- */
static u32 g_przel;                       /* nazwane zdarzenie: druga kopia DLL (przycisk) prosi o przełączenie */
static void hook_evh(u32 ctx, u32 id)
{
    { u32 w = g_evw; g_evl[w % NEVL] = id; g_evw = w + 1; }
    for (int i = 0; i < 3; i++)
        if (EV_MENU[i] && id == EV_MENU[i]) {       /* fabryczne wyszukiwanie ładowarek -> nasz ekran */
            if (g_ready && !g_cam) { g_widok = 0; g_want = 1; if (g_ev) CE(EventModify, g_ev, 3); }
            return;
        }
    if (EV_CAMON && id == EV_CAMON) {
        g_cam = 1;
        if (g_want) { g_want = 0; g_camhid = 1; }
        if (g_ev) CE(EventModify, g_ev, 3);
    } else if (EV_CAMOFF && id == EV_CAMOFF) {
        g_cam = 0;
        if (g_camhid) { g_camhid = 0; if (g_ready) g_want = 1; }
        if (g_ev) CE(EventModify, g_ev, 3);
    }
    if (EV_TOGGLE && id == EV_TOGGLE) {
        u32 t = CE0(GetTickCount);
        if (t - g_lastacc > 400) { g_lastacc = t; if (g_cam) g_camhid ^= 1; else if (g_ready) g_want ^= 1; if (g_ev) CE(EventModify, g_ev, 3); }
        if (g_tryb & 1) return;                    /* z autostartu przycisk jest tylko nasz */
    } else {
        for (int i = 0; i < 3; i++)
            if (EV_INNE[i] && id == EV_INNE[i]) { g_camhid = 0; if (g_want) { g_want = 0; if (g_ev) CE(EventModify, g_ev, 3); } }
    }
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
    /* inny ekran (np. baterii) mógł już podmienić slot: w slocie jest wtedy jego funkcja, która woła oryginał */
    if (evh && orig_evh) {
        *IAT_EVENTHANDLER = U(hook_evh);
        n = scpy(b, orig_evh == evh ? "hook ok" : "hook ok (za innym programem ");
        if (orig_evh != evh) { n += whex(b + n, orig_evh, 8); b[n++] = ')'; }
    } else n = scpy(b, "hook FAILED");
    line(b, n);
}

/* ---------------- główna pętla ---------------- */
IMPORT(FreeLibraryAndExitThread);
static u32 worker(void *arg)
{
    char b[96]; int n;
    /* jedna kopia programu: z autostartu (wblad.dll) i z przycisku (wbN.dll) to dwa moduły; druga tylko
     * przełącza ekran pierwszej przez nazwane zdarzenie i kończy się */
    g_przel = CE(CreateEventW, 0, 0, 0, U(L"WBLAD_PRZELACZ"));
    if (g_przel && CE0(GetLastError) == 183) {        /* ERROR_ALREADY_EXISTS */
        CE(EventModify, g_przel, 3); CE(CloseHandle, g_przel);
        CE(FreeLibraryAndExitThread, U(g_hinst), 0);
        return 0;
    }
    CE(SetKMode, 1);
    u16 st[8]; CE(GetLocalTime, U(st));
    n = scpy(b, "=== WB ladowarki start "); n += wdec(b + n, st[0]); b[n++] = '-'; n += wdec(b + n, st[1]); b[n++] = '-';
    n += wdec(b + n, st[3]); b[n++] = ' '; n += wdec(b + n, st[4]); b[n++] = ':'; n += wdec(b + n, st[5]); line(b, n);
    {
        u32 p[11] = { 0x0871, 0x01cd81e4, 0x0068, 0x0067, 0, 0, 0, 0, 0, 0, 0 };
        self_params(g_hinst, p, 11);
        EV_TOGGLE = p[0]; IAT_EVENTHANDLER = (volatile u32 *)p[1]; EV_CAMON = p[2]; EV_CAMOFF = p[3];
        EV_INNE[0] = p[4]; EV_INNE[1] = p[5]; EV_INNE[2] = p[6]; EV_MENU[0] = p[7]; EV_MENU[1] = p[8]; EV_MENU[2] = p[9]; g_tryb = p[10];
        n = scpy(b, "przycisk 0x"); n += whex(b + n, EV_TOGGLE, 3); n += scpy(b + n, " inne 0x"); n += whex(b + n, p[4], 3);
        n += scpy(b + n, ",0x"); n += whex(b + n, p[5], 3); n += scpy(b + n, ",0x"); n += whex(b + n, p[6], 3);
        n += scpy(b + n, " menu 0x"); n += whex(b + n, p[7], 3); n += scpy(b + n, ",0x"); n += whex(b + n, p[8], 3);
        n += scpy(b + n, ",0x"); n += whex(b + n, p[9], 3); n += scpy(b + n, " tryb "); n += wdec(b + n, p[10]); line(b, n);
    }
    u32 t0 = CE0(GetTickCount);
    int k = wczytaj_katalog();
    g_filtr0 = g_filtr; wczytaj_filtr();
    n = scpy(b, "katalog "); n += wdec(b + n, k); n += scpy(b + n, " stacji="); n += wdec(b + n, g_n);
    n += scpy(b + n, " filtr="); n += wdec(b + n, g_filtr); n += scpy(b + n, " ms="); n += wdec(b + n, CE0(GetTickCount) - t0); line(b, n);
    u32 obj = CE(LoadLibraryW, U(L"OBJDLL.dll"));
    fn_gid = obj ? CE(GetProcAddressW, obj, U(L"OBJ_GpsInfo_getObjID")) : 0;
    fn_gread = obj ? CE(GetProcAddressW, obj, U(L"OBJ_GpsInfo_read")) : 0;
    if (czytaj_gps()) { g_poszrodlo = 1; zapisz_poz(); }
    else if (wczytaj_poz()) g_poszrodlo = 2;
    n = scpy(b, "pozycja "); n += wdec(b + n, g_poszrodlo); b[n++] = ' '; n += wdec(b + n, g_lat); b[n++] = ' '; n += wdec(b + n, g_lon); line(b, n);
    install_hook();
    g_aui = CE(FindWindowW, U(L"AUIAPP"), 0);
    if (g_aui) g_auiold = CE(SetWindowLongW, g_aui, (u32)-4, U(aui_hook));
    n = scpy(b, g_auiold ? "dotyk ok" : "dotyk NIEDOSTEPNY (brak okna AUIAPP)"); line(b, n);
    int duok = PL(1, 0x10) == W && PL(1, 0x14) == H;
    if (duok) {
        u32 phys = 0;
        u32 va = CE(AllocPhysMem, W * H * 2 * 2, 0x04 | 0x200, 0, 0, U(&phys));
        if (va && phys) { fbphys[0] = phys & 0x1ffffff0u; fbphys[1] = (phys + W * H * 2) & 0x1ffffff0u; }
        else duok = 0;
    }
    line(duok ? "ekran ok" : "ekran NIEDOSTEPNY", duok ? 8 : 17);
    lflush();
    g_ev = CE(CreateEventW, 0, 0, 0, 0);
    u32 h = CE(CreateThread, 0, 0, U(keeper), 0, 0, 0);
    if (h) { CE(CeSetThreadPriority, h, 150); CE(CloseHandle, h); }
    if (!duok) return 0;
    if (g_rec) siec_start();
    { u32 tr = CE0(GetTickCount); szukaj();
      cur = 0; fb = (volatile u16 *)(0xa0000000u | fbphys[0]); render(); g_front = fbphys[0]; cur = 1;
      n = scpy(b, "pierwszy obraz ms="); n += wdec(b + n, CE0(GetTickCount) - tr); n += scpy(b + n, " najblizsza 10m="); n += wdec(b + n, g_nb ? g_bd[0] : -1); line(b, n); }
    g_ready = 1; g_want = !(g_tryb & 1);
    u32 tpoz = CE0(GetTickCount), tzap = tpoz, wasvis = 0, nshow = 0, evr = g_evw;
    for (;;) {
        u32 now = CE0(GetTickCount);
        int redraw = 0;
        if (g_visible && !wasvis) { redraw = 1; tpoz = 0; g_widok = 0; }
        if (g_tap) {
            g_tap = 0;
            int r = dotyk(g_tapx, g_tapy);
            n = scpy(b, "dotyk "); n += wdec(b + n, g_tapx); b[n++] = ','; n += wdec(b + n, g_tapy);
            n += scpy(b + n, " widok="); n += wdec(b + n, g_widok); n += scpy(b + n, " filtr="); n += wdec(b + n, g_filtr); line(b, n); lflush();
            if (r) redraw = 1;
        }
        wasvis = g_visible;
        if (g_visible && now - tpoz >= 5000) {
            tpoz = now;
            if (czytaj_gps()) {
                if (g_poszrodlo != 1) redraw = 1;
                g_poszrodlo = 1;
                if (now - tzap >= 60000) { zapisz_poz(); tzap = now; }
            }
            redraw = 1;
        }
        if (g_przel && !CE(WaitForSingleObject, g_przel, 0)) {   /* naciśnięcie z drugiej kopii (przycisk) */
            if (g_cam) g_camhid ^= 1; else g_want ^= 1;
        }
        if (evr != g_evw) {                          /* zdarzenia do logu: po nich widać numer pozycji menu */
            if (g_evw - evr > NEVL) evr = g_evw - NEVL;
            while (evr != g_evw) { n = scpy(b, "zdarzenie 0x"); n += whex(b + n, g_evl[evr % NEVL], 4); line(b, n); evr++; }
            lflush();
        }
        if (g_nshow != nshow) { nshow = g_nshow; n = scpy(b, "pokaz, najblizsza 10m="); n += wdec(b + n, g_nb ? g_bd[0] : -1); line(b, n); lflush(); }
        if (redraw && g_visible) {
            szukaj();
            fb = (volatile u16 *)(0xa0000000u | fbphys[cur]);
            render();
            g_front = fbphys[cur];
            cur ^= 1;
        }
        if (g_ev) CE(WaitForSingleObject, g_ev, 200); else CE(Sleep, 200);
    }
    return 0;
}

int DllMain(void *hinst, u32 reason, void *reserved)
{
    if (reason == 1 && !g_started) { g_started = 1; g_hinst = hinst; u32 h = CE(CreateThread, 0, 0, U(worker), 0, 0, 0); if (h) CE(CloseHandle, h); }
    return 1;
}
