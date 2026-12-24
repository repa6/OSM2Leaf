/* wblock.c - samoblokada karty mapy ZE0 w trybie aktualizacji (leafmod).
 *
 * Port MapCardLock (OSM2Leaf tools/mapcard-lock/MapCardLock.cpp, GPL-3.0-or-later)
 * na nasz toolchain (sh4-linux-gnu-gcc + mkpe.py). Ekran przez GDIS jak w LeafSDTools
 * (Display.cpp, GPL-3.0, developerfromjokela/leafsdtools), odczyt PIN-u jak LeafSDTools
 * ReadSingleFlashBlock/ReadFullSDPin (QY7, przedlift: FMD1:, blok 5, +0x100).
 *
 * Program zastępuje PRGUpdate.exe w obu bankach obrazu B karty (card_selflock.py).
 * Obraz B radio uruchamia tylko w trybie aktualizacji oprogramowania, a ten tryb -
 * inaczej niż normalny - przyjmuje kartę bez hasła. W normalnej pracy (NK1 z flasha
 * + obraz A z karty) obraz B nie jest używany, więc karta działa jak zwykle.
 *
 * Kolejność (różnica względem MapCardLock): NAJPIERW CApi_SetBootMode(0), dopiero potem
 * blokada. Radio nie zostanie w trybie aktualizacji, nawet gdyby coś dalej padło.
 *
 * Zachowanie:
 *  - karta bez hasła: po 10 s ustawia hasło CMD42 = PIN tej jednostki (SET_PWD na DSK1:,
 *    karta, z której radio wystartowało) i sprawdza (LOCK+UNLOCK). Do 5 prób.
 *  - karta już z hasłem tego auta: nic nie zmienia (odblokowanie: Ustawienia > Inne).
 *  - nie da się odczytać PIN-u / blok PROD bez podpisu / PIN pusty: nic nie zmienia.
 *  - PIN nigdy nie trafia na ekran, do logu ani na kartę; po użyciu jest zerowany.
 *  - przed sprawdzeniem karty czeka (do 20 s), aż pojawi się DSK1: (wcześniej za szybkie
 *    sprawdzenie brało zablokowaną kartę za kartę bez hasła),
 *  - na końcu po 8 s sam naciska fabryczne Yes (RESTART): kasuje żądanie aktualizacji
 *    i restartuje radio, więc kolejne uruchomienie jest już zwykłe.
 * Log (bez PIN-u): \SystemSD\wblock.log.
 *
 * Marker dla card_selflock.py: "MAP CARD LOCK".
 * SPDX-License-Identifier: GPL-3.0-or-later
 */
#include "ce.h"
#include "fonts.h"
IMPORT(CreateFileW); IMPORT(CloseHandle); IMPORT(DeviceIoControl); IMPORT(WriteFile);
IMPORT(SetFilePointer); IMPORT(FlushFileBuffers); IMPORT(Sleep); IMPORT(GetLastError);
IMPORT(LoadLibraryW); IMPORT(GetProcAddressW); IMPORT(FreeLibrary); IMPORT(QueryAPISetID);
IMPORT(GetTickCount); IMPORT(mouse_event);
IMPORT(EnumWindows); IMPORT(GetWindow); IMPORT(GetClassNameW); IMPORT(GetWindowTextW); IMPORT(GetWindowRect);
IMPORT(IsWindowVisible); IMPORT(PostMessageW); IMPORT(SendMessageW); IMPORT(FindWindowW);

#define W 800
#define H 480

#define FMD_READ      0x80112000u
#define PROD_BLOCK    5
#define PROD_LEN      0x2D1
#define PIN_OFF       0x100
#define PIN_LEN       0x10
#define SD_SET_PWD    0x80032014u
#define SD_LOCK       0x80032018u
#define SD_UNLOCK     0x8003201Cu
#define SDC_INIT      0x80032004u
#define AUTO_LOCK_S   10
#define DSK_WAIT_S    20      /* DSK1: pojawia się kilka s po starcie trybu aktualizacji */
#define AUTO_RESTART_S 8

/* kolory (RGB565): funkcyjne jak w G1000 */
#define C_BG     0x0000
#define C_WHITE  0xFFFF
#define C_GREY   0x8410
#define C_CYAN   0x07FF
#define C_GREEN  0x07E0
#define C_AMBER  0xFD20
#define C_RED    0xF800

static const char marker[] __attribute__((used)) = "MAP CARD LOCK - leafmod wblock 2";

/* ---------------- log ---------------- */
static char lb[2048]; static int ll;
static int scpy(char *d, const char *s) { int n = 0; while (s[n]) { d[n] = s[n]; n++; } return n; }
static int whex(char *d, u32 v) { const char *h = "0123456789abcdef"; for (int i = 0; i < 8; i++) d[i] = h[(v >> (28 - 4 * i)) & 15]; return 8; }
static void logln(const char *s)
{
    int n = 0; while (s[n] && ll < (int)sizeof(lb) - 2) lb[ll++] = s[n++];
    lb[ll++] = '\r'; lb[ll++] = '\n';
}
static void logkv(const char *s, u32 v)
{
    char b[120]; int n = scpy(b, s); n += scpy(b + n, " 0x"); n += whex(b + n, v); b[n] = 0; logln(b);
}
static void flush(void)
{
    if (!ll) return;
    u32 f = CE(CreateFileW, U(L"\\SystemSD\\wblock.log"), 0x40000000, 1, 0, 4, 0x80, 0); /* OPEN_ALWAYS */
    if (f != 0xFFFFFFFF) {
        u32 wr; CE(SetFilePointer, f, 0, 0, 2);
        CE(WriteFile, f, U(lb), ll, U(&wr), 0); CE(FlushFileBuffers, f); CE(CloseHandle, f);
    }
    ll = 0;
}

/* ---------------- ekran (GDIS, jak LeafSDTools Display.cpp) ---------------- */
typedef struct { u32 size, height, width, pixelFormat, unknown1, unknown2, flags, unknown3,
                 buffer, unknown4, bufferSize, r2c, r30, r34, r38; } gdis_surface_t;     /* 0x3c */
typedef struct { u32 size, r2, r3, width, height, r1, r5, width2, height2, r4,
                 max_level, format, flags; } gdis_ctx_t;                                  /* 0x34 */
static int g_api = -1;
static gdis_surface_t g_surf[2];
static u32 g_sh[2] = { 0xFFFFFFFF, 0xFFFFFFFF };
static int g_disp;                       /* 1 = ekran działa */
static volatile u16 *fb;

static void *gdis(int idx) { return (void *)(u32)(((g_api << 8) | idx) * -2 + -0x1ff); }
static u32 gcall(int idx, int n, u32 a0, u32 a1, u32 a2, u32 a3, u32 a4)
{
    const u32 a[5] = { a0, a1, a2, a3, a4 };
    return ce_call(gdis(idx), n, a);
}
static int disp_init(void)
{
    g_api = (int)CE(QueryAPISetID, U("GDIS"));
    logkv("gdis api", (u32)g_api);
    if (g_api == -1) return 0;
    for (int i = 0; i < 2; i++) {
        u32 *p = (u32 *)&g_surf[i]; for (unsigned k = 0; k < sizeof(gdis_surface_t) / 4; k++) p[k] = 0;
        g_surf[i].size = 0x3c; g_surf[i].height = H; g_surf[i].width = W;
        g_surf[i].pixelFormat = 0x353635; g_surf[i].unknown1 = 0x10;
        g_surf[i].unknown2 = 0x10 + i * 10; g_surf[i].flags = 0x81;
        u32 r = gcall(3, 2, U(&g_surf[i]), U(&g_sh[i]), 0, 0, 0);       /* GdisInitSurface */
        logkv("init surface", r);
        if (r != 0) { g_sh[i] = 0xFFFFFFFF; if (i == 0) return 0; }
    }
    u32 ctx = 0;
    u32 r = gcall(0x15, 3, g_sh[0], 1, U(&ctx), 0, 0);                    /* GdisCreateContext */
    logkv("create ctx", r);
    if (r == 0) {
        gdis_ctx_t c; u32 *p = (u32 *)&c; for (unsigned k = 0; k < sizeof(c) / 4; k++) p[k] = 0;
        c.size = 0x34; c.width = W; c.height = H; c.width2 = W; c.height2 = H;
        c.max_level = 0xff; c.format = 7; c.flags = 0x4000;
        logkv("config ctx", gcall(6, 2, g_sh[0], U(&c), 0, 0, 0));        /* GdisConfigureContext */
        logkv("get ctx", gcall(0x16, 2, ctx, 0, 0, 0, 0));                /* GdisGetContext */
        logkv("render param", gcall(0x1C, 3, ctx, 2, 1000, 0, 0));        /* GdisSetRenderParam */
    }
    return 1;
}
static int lock_fb(void)
{
    if (!g_disp) return 0;
    u32 p = 0;
    u32 r = gcall(0xC, 5, g_sh[0], 0, 0xFFFFFFFF, 0, U(&p));              /* GdisLockSurface (alt) */
    if (r != 0 || !p) { logkv("lock fb err", r); return 0; }
    fb = (volatile u16 *)p;
    return 1;
}
static void unlock_fb(void) { if (g_disp) gcall(0xD, 1, g_sh[0], 0, 0, 0, 0); }   /* GdisUnlockSurface */

static void fill(int x, int y, int w, int h, u16 c)
{
    if (x < 0) { w += x; x = 0; } if (y < 0) { h += y; y = 0; }
    if (x + w > W) w = W - x; if (y + h > H) h = H - y;
    for (int j = y; j < y + h; j++) { volatile u16 *p = fb + j * W + x; for (int i = 0; i < w; i++) p[i] = c; }
}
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
static int text(const font_t *f, int x, int y, const char *s, u16 fg, u16 bg)
{
    while (*s) {
        int cp = utf8(&s);
        const glyph_t *g = findg(f, cp);
        if (!g) { g = findg(f, '?'); if (!g) continue; }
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
        x += g->adv;
    }
    return x;
}

static int g_y = 120;                     /* kursor kolejnych linii */
static void banner(void)
{
    if (!lock_fb()) return;
    fill(0, 0, W, H, C_BG);
    text(&f30m, 40, 30, "BLOKADA KARTY MAPY", C_WHITE, C_BG);
    text(&f15, 40, 78, "MAP CARD LOCK  -  leafmod", C_GREY, C_BG);
    fill(40, 104, W - 80, 2, C_GREY);
    unlock_fb();
}
static void say(const char *s, u16 c)
{
    logln(s);
    if (!lock_fb()) return;
    text(&f20m, 40, g_y, s, c, C_BG);
    unlock_fb();
    g_y += 32;
}
static void say_big(const char *s, u16 c)
{
    logln(s);
    if (!lock_fb()) return;
    text(&f30m, 40, g_y + 6, s, c, C_BG);
    unlock_fb();
    g_y += 52;
}
static void countdown(int s)               /* "Start za N s" w jednym miejscu */
{
    if (!lock_fb()) return;
    char b[48]; int n = scpy(b, "Start za "); if (s >= 10) b[n++] = '0' + s / 10; b[n++] = '0' + s % 10;
    n += scpy(b + n, " s"); b[n] = 0;
    fill(40, g_y - 4, 400, 32, C_BG);
    text(&f20m, 40, g_y, b, C_AMBER, C_BG);
    unlock_fb();
}

static void restart_countdown(int s)       /* pod przyciskiem RESTART */
{
    if (!lock_fb()) return;
    char b[48]; int n = scpy(b, "Restart za "); if (s >= 10) b[n++] = '0' + s / 10; b[n++] = '0' + s % 10;
    n += scpy(b + n, " s"); b[n] = 0;
    fill(380, 418, 400, 28, C_BG);
    text(&f20m, 380, 420, b, C_AMBER, C_BG);
    unlock_fb();
}

/* Pod naszym ekranem działa fabryczny UpdateMng z pytaniem "cancel the update?" i przyciskiem
 * Yes w tym miejscu (800x480: x 180-358, y 366-416). Yes kasuje żądanie aktualizacji w NOR (rekord
 * VEUP) i restartuje radio - fabryczna droga wyjścia. Rysujemy w tym miejscu przycisk, dotyk
 * trafia do UpdateMng. Tylko na końcu, żeby dotyk nie przerwał blokady. */
static void restart_btn(void)
{
    if (!lock_fb()) return;
    fill(180, 366, 178, 50, C_GREY);
    fill(183, 369, 172, 44, 0x2104);
    text(&f20m, 222, 378, "RESTART", C_WHITE, 0x2104);
    text(&f15, 380, 372, "albo dotknij RESTART:", C_GREY, C_BG);
    text(&f15, 380, 394, "fabryczne wyjście z aktualizacji", C_GREY, C_BG);
    unlock_fb();
}

/* ---------------- tryb aktualizacji, karta, PIN ---------------- */
static int leave_update(void)
{
    u32 h = CE(LoadLibraryW, U(L"COMMONDLL.DLL"));
    if (!h) { logkv("COMMONDLL not loaded", CE0(GetLastError)); return 0; }
    void *fn = (void *)CE(GetProcAddressW, h, U(L"CApi_SetBootMode"));
    if (!fn) { logkv("CApi_SetBootMode missing", CE0(GetLastError)); CE(FreeLibrary, h); return 0; }
    const u32 a[4] = { 0, 0, 0, 0 };
    u32 r = ce_call(fn, 1, a);
    logkv("SetBootMode(0)", r);
    CE(FreeLibrary, h);
    return 1;
}
static void init_sd(void)                  /* jak LeafSDTools InitSDCards */
{
    u32 h = CE(CreateFileW, U(L"SDC1:"), 0xC0000000u, 0, 0, 3, 0, 0);
    if (h == 0xFFFFFFFF) { logkv("SDC1 open err", CE0(GetLastError)); return; }
    unsigned short idx = 0;
    for (int i = 0; i < 2; i++) {
        if (!CE(DeviceIoControl, h, SDC_INIT, U(&idx), 2, 0, 0, 0, 0)) break;
        idx++;
    }
    CE(CloseHandle, h);
}
static u32 sd_ioctl(u32 code, unsigned char *pwd)
{
    u32 h = CE(CreateFileW, U(L"DSK1:"), 0x80000000u, 3, 0, 3, 0, 0);  /* GENERIC_READ, share RW, OPEN_EXISTING */
    if (h == 0xFFFFFFFF) { logkv("DSK1 open err", CE0(GetLastError)); return 0; }
    u32 ret = 0, ok = CE(DeviceIoControl, h, code, U(pwd), PIN_LEN, 0, 0, U(&ret), 0);
    u32 e = ok ? 0 : CE0(GetLastError);
    CE(CloseHandle, h);
    logkv(ok ? "ioctl ok" : "ioctl err", ok ? code : e);
    return ok;
}
static int wait_dsk(void)                  /* czekaj, aż sterownik karty wystawi DSK1: */
{
    for (int i = 0; i < DSK_WAIT_S * 2; i++) {
        u32 h = CE(CreateFileW, U(L"DSK1:"), 0x80000000u, 3, 0, 3, 0, 0);
        if (h != 0xFFFFFFFF) { CE(CloseHandle, h); logkv("DSK1 gotowy po ms", i * 500); return 1; }
        CE(Sleep, 500);
    }
    logkv("DSK1 brak, ostatni blad", CE0(GetLastError));
    return 0;
}
static void logw(const char *tag, u32 h)    /* klasa, tytuł i prostokąt okna do logu */
{
    WCHAR w[40]; char b[120]; int n = scpy(b, tag);
    u32 r[4] = { 0, 0, 0, 0 };
    CE(GetWindowRect, h, U(r));
    int k = CE(GetClassNameW, h, U(w), 39); n += scpy(b + n, " cls=");
    for (int i = 0; i < k && n < 70; i++) b[n++] = w[i] < 128 ? (char)w[i] : '?';
    k = CE(GetWindowTextW, h, U(w), 39); n += scpy(b + n, " txt=");
    for (int i = 0; i < k && n < 100; i++) b[n++] = w[i] < 128 ? (char)w[i] : '?';
    b[n] = 0; logln(b);
    logkv("  rect l", r[0]); logkv("  rect t", r[1]); logkv("  rect r", r[2]); logkv("  rect b", r[3]);
}
#define YES_X 269
#define YES_Y 391
static u32 g_yes;                           /* okno-przycisk Yes, jeśli jest osobnym oknem */
static void scan_children(u32 parent, int depth)
{
    for (u32 c = CE(GetWindow, parent, 5); c && depth < 3; c = CE(GetWindow, c, 2)) {   /* GW_CHILD, GW_HWNDNEXT */
        logw(depth ? "    child2" : "  child", c);
        u32 r[4] = { 0, 0, 0, 0 }; CE(GetWindowRect, c, U(r));
        if ((int)r[0] <= YES_X && YES_X < (int)r[2] && (int)r[1] <= YES_Y && YES_Y < (int)r[3]) g_yes = c;
        scan_children(c, depth + 1);
    }
}
static u32 g_top[8]; static int g_ntop;
static int enum_cb(u32 h, u32 lp)
{
    if (g_ntop < 8) { g_top[g_ntop++] = h; logw(CE(IsWindowVisible, h) ? "top+" : "top-", h); scan_children(h, 0); }
    return 1;
}
/* Fabryczne wyjście z trybu aktualizacji: "naciśnij" Yes programu UpdateMng (to samo, co dotyk
 * przycisku RESTART). UpdateMng kasuje żądanie aktualizacji (rekord VEUP) i restartuje radio.
 * CApi_SetBootMode(0) samo tego nie robi (w aucie radio wróciło do trybu aktualizacji).
 * Dotyk dostarczamy jak kepdrv: WM_LBUTTONDOWN/UP do okna AUIAPP (sprawdzone w emulatorze). */
static void press_yes(void)
{
    logln("auto RESTART (Yes UpdateMng)");
    u32 aui = CE(FindWindowW, U(L"AUIAPP"), 0);      /* kepdrv wysyła dotyk do okna AUIAPP */
    logkv("AUIAPP", aui);
    if (aui) {
        u32 lp = ((u32)YES_Y << 16) | YES_X;
        CE(PostMessageW, aui, 0x0201, 1, lp);        /* WM_LBUTTONDOWN */
        CE(Sleep, 150);
        CE(PostMessageW, aui, 0x0202, 0, lp);        /* WM_LBUTTONUP */
        flush();
        return;
    }
    g_ntop = 0; g_yes = 0;                           /* bez AUIAPP: szukaj okna pod punktem */
    CE(EnumWindows, U(enum_cb), 0);
    flush();
    if (g_yes) {                                     /* przycisk jako okno: BM_CLICK */
        logw("Yes =", g_yes); flush();
        CE(PostMessageW, g_yes, 0x00F5, 0, 0);
        return;
    }
    for (int i = 0; i < g_ntop; i++) {               /* inaczej: klik w oknie pod punktem */
        u32 r[4] = { 0, 0, 0, 0 }; CE(GetWindowRect, g_top[i], U(r));
        if (!((int)r[0] <= YES_X && YES_X < (int)r[2] && (int)r[1] <= YES_Y && YES_Y < (int)r[3])) continue;
        u32 lp = ((u32)(YES_Y - (int)r[1]) << 16) | (u32)(YES_X - (int)r[0]);
        logw("klik w", g_top[i]); flush();
        CE(PostMessageW, g_top[i], 0x0201, 1, lp);   /* WM_LBUTTONDOWN */
        CE(Sleep, 120);
        CE(PostMessageW, g_top[i], 0x0202, 0, lp);   /* WM_LBUTTONUP */
        return;
    }
    u32 x = YES_X * 65535u / 800u, y = YES_Y * 65535u / 480u;   /* ostatnia próba: zdarzenie myszy */
    logln("mouse_event"); flush();
    CE(mouse_event, 0x8001u, x, y, 0, 0);
    CE(Sleep, 50);
    CE(mouse_event, 0x8003u, x, y, 0, 0);
    CE(Sleep, 120);
    CE(mouse_event, 0x8005u, x, y, 0, 0);
}
static int has_our_pwd(unsigned char *pwd)
{
    if (!sd_ioctl(SD_LOCK, pwd)) return 0;
    sd_ioctl(SD_UNLOCK, pwd);
    return 1;
}
static unsigned char prod[PROD_LEN];
static int read_pin(unsigned char *pin)
{
    for (int i = 0; i < PROD_LEN; i++) prod[i] = 0;
    u32 h = CE(CreateFileW, U(L"FMD1:"), 0xC0000000u, 0, 0, 0, 0, 0);  /* jak LeafSDTools (QY7) */
    if (h == 0xFFFFFFFF) { logkv("FMD1 open err", CE0(GetLastError)); return 0; }
    u32 param[2] = { PROD_BLOCK, 0 }, nret = 0;
    u32 ok = CE(DeviceIoControl, h, FMD_READ, U(param), 8, U(prod), PROD_LEN, U(&nret), 0);
    CE(CloseHandle, h);
    int good = ok && nret == PROD_LEN;
    if (!good) { logkv("PROD read bad, nret", nret); }
    else if (!(prod[0] == 'P' && prod[1] == 'R' && prod[2] == 'O' && prod[3] == 'D')) { logln("PROD: brak podpisu"); good = 0; }
    int zeros = 0, ffs = 0;
    for (int i = 0; i < PIN_LEN; i++) { unsigned char c = prod[PIN_OFF + i]; pin[i] = c; if (c == 0) zeros++; if (c == 0xFF) ffs++; }
    for (int i = 0; i < PROD_LEN; i++) prod[i] = 0;
    if (good && (zeros == PIN_LEN || ffs == PIN_LEN)) { logln("PIN pusty"); good = 0; }
    if (!good) for (int i = 0; i < PIN_LEN; i++) pin[i] = 0;
    return good;
}

/* ---------------- program ---------------- */
int WinMainCRTStartup(u32 inst, u32 prev, u32 cmd, u32 show)
{
    logln("wblock 3 start");
    g_disp = disp_init();
    banner();

    if (leave_update()) say("Tryb aktualizacji wyłączony.", C_CYAN);
    else say("Nie udało się wyłączyć trybu aktualizacji!", C_RED);
    flush();

    init_sd();
    unsigned char pin[PIN_LEN];
    int dsk = wait_dsk();
    if (!dsk) {
        say("Nie widzę karty (DSK1).", C_RED);
        say("Karta bez zmian.", C_WHITE);
        for (volatile unsigned char *p = pin; p < pin + PIN_LEN; p++) *p = 0;
    } else if (!read_pin(pin)) {
        say("Nie mogę odczytać PIN-u jednostki.", C_RED);
        say("Karta bez zmian.", C_WHITE);
    } else if (has_our_pwd(pin)) {
        say("Karta jest już zablokowana do tego auta.", C_GREEN);
        say("Bez zmian. Odblokowanie: Ustawienia > Inne.", C_WHITE);
    } else {
        say("Karta bez hasła. Zablokuję ją do tego auta.", C_WHITE);
        say("Żeby przerwać: wyłącz zapłon.", C_GREY);
        for (int s = AUTO_LOCK_S; s > 0; s--) { countdown(s); CE(Sleep, 1000); }
        countdown(0);
        g_y += 32;
        int done = 0;
        for (int i = 0; i < 5 && !done; i++) {
            if (sd_ioctl(SD_SET_PWD, pin) && has_our_pwd(pin)) done = 1;
            else CE(Sleep, 1000);
        }
        if (done) say_big("ZABLOKOWANA", C_GREEN);
        else {
            say_big("NIE ZABLOKOWANO", C_RED);
            say("Może ma hasło innego auta. Włóż starą kartę.", C_WHITE);
        }
    }
    int maly = g_y > 320;                 /* długa ścieżka: końcowy napis mniejszy, nad przyciskiem */
    for (volatile unsigned char *p = pin; p < pin + PIN_LEN; p++) *p = 0;

    if (maly) say("Wyłącz i włącz auto.", C_AMBER);
    else { g_y += 10; say_big("WYŁĄCZ I WŁĄCZ AUTO", C_AMBER); }
    restart_btn();
    logln("wblock 3 end");
    flush();
    if (dsk) {                                   /* sam wyjdź z trybu aktualizacji */
        for (int s = AUTO_RESTART_S; s > 0; s--) { restart_countdown(s); CE(Sleep, 1000); }
        press_yes();
    }
    for (;;) CE(Sleep, 500);
    return 0;
}
