/* leafspy.c (wb2.dll) - mini LeafSpy na ekranie nawigacji QY7 (X210ECNI.181), szkielet.
 *
 * Niebieski przycisk (SK_HWK_ARRIVE_AREA_CLICK) ładuje DLL; pierwsze załadowanie startuje program,
 * który zostaje w pamięci, i od razu pokazuje ekran. Kolejne naciśnięcia przełączają ekran (przez
 * podsłuch StateContext::EventHandler w ScreenStateCC, slot IAT 0x01cd81e4).
 *
 * Dane: tabela "ostatnia ramka każdego ID" w Vehicle.exe (VcanLIB), rekordy co 0x5c bajtów
 * {u32 id, u32 valid, u8 data[8], ...}; adres znajdowany skanowaniem RAM w trybie jądra.
 * Rejestrator: co sekundę zmienione rekordy do \SystemSD\WB_CAN.TXT (jak wb_canlog.dll).
 * Ekran: własna płaszczyzna P8 (RGB565 800x480, dwa bufory), na wierzchu (DPPR), przywracana
 * po zamknięciu. P2..P7 nietknięte.
 * Druga karta ekranu "12 V": akumulator 12 V z ramki 0x625 (aku12.h) - napięcie, stan ładowania
 * z DC-DC, wykres od startu, ostatnie starty (\SystemSD\WB12V.TXT). Progi: \SystemSD\wb12v.cfg.
 * Ostrzeżenia idą do wb_alerty (pasek u góry ekranu) przez zdarzenie WB12V_ALERT (SetEventData),
 * bieżące dane dla HA przez WB12V_DANE.
 */
#include "ce.h"
#include "fonts.h"
IMPORT(CreateThread); IMPORT(CloseHandle); IMPORT(Sleep); IMPORT(OutputDebugStringW); IMPORT(SetKMode);
IMPORT(GetTickCount); IMPORT(GlobalMemoryStatus); IMPORT(CreateFileW); IMPORT(WriteFile); IMPORT(SetFilePointer);
IMPORT(GetLocalTime); IMPORT(AllocPhysMem); IMPORT(VirtualProtect); IMPORT(LoadLibraryW); IMPORT(GetProcAddressW);
IMPORT(ReadFile); IMPORT(CreateEventW); IMPORT(EventModify); IMPORT(WaitForSingleObject); IMPORT(CeSetThreadPriority);
IMPORT(FindWindowW); IMPORT(SetWindowLongW); IMPORT(CallWindowProcW); IMPORT(GetLastError); IMPORT(FreeLibraryAndExitThread);
IMPORT(SetEventData);

#include "selfcfg.h"
#include "aku12.h"

/* ---------------- stałe ---------------- */
#define W 800
#define H 480
#define DU 0xfff80000u
#define R(o) (*(volatile u32 *)(DU + (o)))
#define DPPR 0x18
#define PL(n, o) R((n) * 0x100 + (o))
static u32 MYPL = 5;                 /* w aucie widoczna jest tylko P5 (P6..P8 nie trafiają na ekran) */
#define NSAVE 40
static volatile u32 *IAT_EVENTHANDLER = (volatile u32 *)0x01cd81e4;   /* .181; inna wersja: 2. liczba w wbN.txt */
static u32 EV_RANGE = 0x086a;
/* kamera cofania (CAMERA_CC_ITR_VIDEO_SCREEN_ON/OFF_REAR, .181: 0x68/0x67): ekran znika przy wstecznym */
static u32 EV_CAMON = 0x0068, EV_CAMOFF = 0x0067, EV_INNE[3];
/* przyciski sprzętowe SK_HWK_* (EV_HWK0..EV_HWK1): MAPA, MENU, BACK, TEL... chowają ekran; COMMON_OPERATION,
 * DAY_NIGHT i ENTER (pokrętło) nie. g_tryb 1: załadowany z autostartu jako ekran po uruchomieniu (wbbat.dll) */
static u32 EV_HWK0, EV_HWK1, g_tryb;
/* komunikaty nawigacji, na które ekran ustępuje jak fabryczny ekran zasięgu: klimatyzacja
 * (HVAC_CC_ITR_AC_OFF_OPE..STATUS_CHANGE_OPE, .181: 0x1e5..0x1ed) - chowa się, a wraca po końcu
 * komunikatu (TIMEOUT_IMP_HVAC_AC_TURN..TURN_OFF, 0xed1..0xed5) albo najpóźniej po KOM_MAX ms */
static u32 EV_KOM0 = 0x1e5, EV_KOM1 = 0x1ed, EV_KOMK0 = 0xed1, EV_KOMK1 = 0xed5;
static volatile u32 g_chwila, g_tchw, g_nchw;
#define KOM_MAX 8000
#define ZX (W - 18 - 128)          /* "Zamknij": to samo miejsce co w ładowarkach */
#define ZY 8
static u32 g_aui, g_auiold, g_przel;
static volatile u32 g_tap, g_tapx, g_tapy;   /* EV_INNE: przyciski innych ekranów na P5 (ładowarki): chowają ten ekran */   /* przycisk przełączający: z pliku o nazwie DLL (leafmod), domyślnie niebieski */
#define RAM_LO 0x08000000u
#define STRIDE 0x5c
#define NREC 18
#define GID_WH 80
#define GID_RESERVE 5            /* żółw ~5 GID: poniżej tego auto nie pojedzie */
#define GID_LBW 49
#define GID_VLBW 24
#define GID_NEW 281              /* 24 kWh, nowa bateria */

/* kolory RGB565 */
#define C_BLACK 0x0000
#define C_WHITE 0xffff
#define C_TEXT  0xe73c           /* #E8E8E8 */
#define C_GREY  0x9d14           /* #9AA0A6 */
#define C_DIM   0x8c92           /* #8A9096 */
#define C_LINE  0x2945           /* #2A2A2A */
#define C_BOX   0x18c3           /* #1A1A1A */
#define C_BORD  0x39c7           /* #3A3A3A */
#define C_CYAN  0x065f           /* #00C8FF */
#define C_GREEN 0x068d           /* #00D26A */
#define C_AMBER 0xfd80           /* #FFB000 */
#define C_RED   0xf9c6           /* #FF3B30 */
#define C_RED2  0xfb4c           /* #FF6B60 */

/* ---------------- stan ---------------- */
static void *g_hinst;
static u32 g_started, g_tab, g_ramhi = 0x10000000u;
static volatile u32 g_cam, g_camhid, g_ncam;
/* obraz kamery bez zdarzenia (np. wsteczny włączony zanim program wystartował): nawigacja wyłącza wtedy
 * swój najwyższy poziom w DPPR (bit 3 najniższej cyfry: 7600b098 -> 7600b110/b104/9180...). */
static volatile u32 g_camdu, g_ncamdu, g_tshow, g_hidewhy, g_nhw;
#define NEVL 32
static volatile u32 g_evl[NEVL][2], g_evw;   /* zdarzenia ScreenState przy otwartym ekranie: (czas, id) */
static volatile u32 g_want, g_visible, g_ready, g_lastacc, g_ev, g_front, g_nshow, g_nhide;
#define KEYLOG 16
static volatile u32 g_keyt[KEYLOG], g_keyacc[KEYLOG], g_keyw;   /* naciśnięcia do logu (zapisuje worker) */
static u32 orig_evh, g_tdraw;
static u32 rec[NREC][4];         /* id, valid, d0..3, d4..7 */

struct vals {
    int ok5b3, ok510, ok260, ok5c5;
    int gids, soh, bars, temp10;           /* temp °C*10 */
    int klima100, klima_on, out10;
    int avail, regen, motor_raw;
    int odo;
    int chg;                               /* 0x510 bajt 1 bity 0-2: 0 nie, 1 AC 110 V, 2 AC, 3 CHAdeMO */
};
static struct vals V;
#define LADN 4
static struct { u32 t0, t[LADN]; int g0, glast, n; } L;   /* bieżące ładowanie: czasy kolejnych przyrostów GID */
/* moc ładowania teraz (0,1 kW): z ostatnich przyrostów GID; gdy kolejny się spóźnia, maleje */
static int lad_teraz(u32 now)
{
    if (L.n < 2) return -1;
    u32 okno = L.t[L.n - 1] - L.t[0], krok = okno / (L.n - 1), od = now - L.t[L.n - 1];
    if (!okno) return -1;
    if (od > krok) return (int)(GID_WH * 36000u / (od ? od : 1));          /* 1 GID w czasie od ostatniego */
    return (int)((u32)(L.n - 1) * GID_WH * 36000u / okno);
}
static int lad_srednio(u32 now)
{
    u32 dt = now - L.t0;
    if (!L.t0 || dt < 60000 || V.gids <= L.g0) return -1;
    return (int)((u32)(V.gids - L.g0) * GID_WH * 36000u / dt);
}
static int trip_gid0 = -1, trip_odo0 = -1;
static aku_t A;                          /* akumulator 12 V */
static volatile u32 g_strona;            /* 0 bateria, 1 akumulator 12 V */
#define NSTART 10
static short st_v[NSTART]; static int st_n;   /* napięcie na starcie z poprzednich uruchomień (cV) */
static u32 g_ev12a, g_ev12d, g_seq12; static int g_hist_zap, g_stan12 = -1;
/* moc z 0x260 bajty 2-3: P[kW] ~ ((raw >> 4) - 400) * 0.162. Kalibracja wstępna z jazdy 21.12:
 * 400 (0x1900) na postoju, maks. 925 = ~85 kW (Leaf ZE0: 80 kW), całka zgodna ze spadkiem 15 GID. */
#define P_ZERO 400
#define P_MW_PER_UNIT 162                /* W na jednostkę (0,162 kW) */
static u32 e_pos_ws, e_neg_ws;          /* energia w W*s (32 bity: bez 64-bitowego dzielenia z libgcc) */
static u32 e_kli_ws; static int e_kli_rem;   /* klimatyzacja/ogrzewanie z 0x510 (moc chwilowa, 0,25 kW) */
static int g_pkw10;                      /* moc napędu teraz, 0,1 kW (ze skali P_MW_PER_UNIT) */
/* szybki log do kalibracji: co 100 ms 0x260 i 0x510 (bajty 0-3), \SystemSD\WBFAST.TXT, do 20 MB */
static char fb_l[4096]; static int fb_n; static u32 fb_tot;
static int e_pos_rem, e_neg_rem;         /* reszta w W*ms */
static u32 p_last_t;

/* ---------------- drobne ---------------- */
static int whex(char *d, u32 v, int n) { const char *h = "0123456789abcdef"; for (int i = 0; i < n; i++) d[i] = h[(v >> (4 * (n - 1 - i))) & 15]; return n; }
static int wdec(char *d, int v) { char t[12]; int n = 0, neg = v < 0; if (neg) v = -v; do { t[n++] = '0' + v % 10; v /= 10; } while (v); int k = 0; if (neg) d[k++] = '-'; for (int i = 0; i < n; i++) d[k++] = t[n - 1 - i]; return k; }
static int scpy(char *d, const char *s) { int n = 0; while (s[n]) { d[n] = s[n]; n++; } return n; }
static int sncmp(const char *a, const char *b, int n) { for (int i = 0; i < n; i++) if (a[i] != b[i]) return 1; return 0; }
/* liczba z 1 lub 2 miejscami po przecinku: v = wartość * 10^dec */
static int wfix(char *d, int v, int dec)
{
    int n = 0; if (v < 0) { d[n++] = '-'; v = -v; }
    int p = dec == 2 ? 100 : 10;
    n += wdec(d + n, v / p); d[n++] = ',';
    int f = v % p; if (dec == 2 && f < 10) d[n++] = '0';
    n += wdec(d + n, f); return n;
}

/* ---------------- log ---------------- */
static char lb[8192]; static int ll;
static void lflush(void)
{
    if (!ll) return;
    u32 f = CE(CreateFileW, U(L"\\SystemSD\\WB_CAN.TXT"), 0x40000000, 1, 0, 4, 0x80, 0);
    if (f != 0xFFFFFFFF) { u32 wr; CE(SetFilePointer, f, 0, 0, 2); CE(WriteFile, f, U(lb), ll, U(&wr), 0); CE(CloseHandle, f); }
    ll = 0;
}
static void line(const char *s, int n)
{
    if (ll + n + 2 > (int)sizeof(lb)) lflush();
    for (int i = 0; i < n; i++) lb[ll++] = s[i];
    lb[ll++] = '\r'; lb[ll++] = '\n';
    WCHAR w[100]; int k = 0; for (; k < n && k < 96; k++) w[k] = (unsigned char)s[k]; w[k++] = '\r'; w[k++] = '\n'; w[k] = 0;
    CE(OutputDebugStringW, U(w));
}

/* ---------------- dane ---------------- */
static u32 rd32(u32 phys) { return *(volatile u32 *)(0xa0000000u | phys); }
static u32 find_table(void)
{
    for (u32 p = RAM_LO; p < g_ramhi - 0x800; p += 4) {
        if (*(volatile u32 *)(0x80000000u | p) != 0x260) continue;
        if (rd32(p + STRIDE) == 0x280 && rd32(p + 2 * STRIDE) == 0x2de && rd32(p + 5 * STRIDE) == 0x50d
            && rd32(p + 10 * STRIDE) == 0x5c5) return p - STRIDE;
    }
    return 0;
}
static const unsigned char *recdata(u32 id)
{
    for (int r = 0; r < NREC; r++) if (rec[r][0] == id && rec[r][1]) return (const unsigned char *)&rec[r][2];
    return 0;
}
static void read_table(u32 now, u32 t0, int full)
{
    char b[96]; int n;
    for (int r = 0; r < NREC; r++) {
        u32 a = g_tab + r * STRIDE;
        u32 id = rd32(a), v = rd32(a + 4), d0 = rd32(a + 8), d1 = rd32(a + 12);
        int ch = full || rec[r][1] != v || rec[r][2] != d0 || rec[r][3] != d1;
        rec[r][0] = id; rec[r][1] = v; rec[r][2] = d0; rec[r][3] = d1;
        if (!ch) continue;
        n = wdec(b, now - t0); b[n++] = ' '; n += whex(b + n, id, 3); b[n++] = ' '; n += wdec(b + n, v); b[n++] = ' ';
        const unsigned char *db = (const unsigned char *)&rec[r][2];
        for (int i = 0; i < 8; i++) n += whex(b + n, db[i], 2);
        line(b, n);
    }
    const unsigned char *d;
    /* 0x5b3 bajt 0: temperatura pakietu 0,5 °C/bit od -40 °C (zgodne z 0x5C0 LB_HistData_Temperature
     * i wskaźnikiem w aucie; 0xfe/0xff = brak) */
    if ((d = recdata(0x5b3))) { V.ok5b3 = 1; if (d[0] < 0xfe) V.temp10 = d[0] * 5 - 400; V.soh = d[1] >> 1; V.gids = ((d[4] & 1) << 8) | d[5]; V.bars = (d[6] >> 3) & 0x1f; }
    if ((d = recdata(0x510))) { V.ok510 = 1; V.chg = d[1] & 7; V.klima100 = ((d[3] >> 1) & 0x3f) * 25; V.klima_on = (d[3] >> 7) & 1; V.out10 = d[7] * 5 - 400; }
    if ((d = recdata(0x260))) { V.ok260 = 1; V.avail = d[0]; V.regen = d[1]; V.motor_raw = (d[2] << 8) | d[3]; }
    if ((d = recdata(0x5c5))) { V.ok5c5 = 1; V.odo = (d[1] << 16) | (d[2] << 8) | d[3]; }
    {
        const unsigned char *a = recdata(0x625), *r = recdata(0x50a);
        aku_krok(&A, now, a && (a[3] & 0x10) ? a[2] : -1, r ? (r[0] >> 7) & 1 : -1);
    }
    if (V.ok5b3 && trip_gid0 < 0) trip_gid0 = V.gids;
    /* ładowanie: moc z przyrostu GID (1 GID = 80 Wh) */
    if (V.chg && V.ok5b3) {
        if (!L.t0) { L.t0 = now; L.g0 = V.gids; L.n = 0; L.glast = V.gids; }
        if (V.gids > L.glast) {
            if (L.n == LADN) { for (int i = 1; i < LADN; i++) L.t[i - 1] = L.t[i]; L.n--; }
            L.t[L.n++] = now; L.glast = V.gids;
        }
    } else if (!V.chg) L.t0 = 0;
    if (V.ok5c5 && trip_odo0 < 0) trip_odo0 = V.odo;
}

/* ---------------- rysowanie ---------------- */
static volatile u16 *fb;          /* bufor, w który rysujemy (P2, bez cache) */
static u32 fbphys[2], cur;
static void fill(int x, int y, int w, int h, u16 c)
{
    if (x < 0) { w += x; x = 0; } if (y < 0) { h += y; y = 0; }
    if (x + w > W) w = W - x; if (y + h > H) h = H - y;
    for (int j = y; j < y + h; j++) { volatile u16 *p = fb + j * W + x; for (int i = 0; i < w; i++) p[i] = c; }
}
static void frame(int x, int y, int w, int h, int t, u16 c)
{ fill(x, y, w, t, c); fill(x, y + h - t, w, t, c); fill(x, y, t, h, c); fill(x + w - t, y, t, h, c); }
static u16 blend(u16 bg, u16 fg, int a)  /* a: 0..15 */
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
/* tekst od (x,y) = lewy górny róg linii; zwraca x za tekstem */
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
static int twidth(const font_t *f, const char *s)
{ int w = 0; while (*s) { const glyph_t *g = findg(f, utf8(&s)); if (g) w += g->adv; } return w; }

static void tile(int x, int y, int w, int h, const char *label, const char *val, const char *unit, u16 vc)
{
    frame(x, y, w, h, 2, C_LINE);
    text(&f13, x + 10, y + 8, label, C_GREY, C_BLACK);
    int e = text(&f26m, x + 10, y + 26, val, vc, C_BLACK);
    if (unit) text(&f15, e + 6, y + 36, unit, C_GREY, C_BLACK);
}

/* karty w nagłówku: BATERIA | 12 V (dotyk przełącza) */
static int tab_x[3];
static void naglowek(void)
{
    static const char *T[2] = { "BATERIA", "12 V" };
    int x = 18;
    for (int i = 0; i < 2; i++) {
        int w = twidth(&f22b, T[i]);
        tab_x[i] = x - 10;
        int on = (int)g_strona == i;
        text(&f22b, x, 14, T[i], on ? C_CYAN : C_GREY, C_BLACK);
        if (on) fill(x, 44, w, 3, C_CYAN);
        x += w + 28;
        if (!i) fill(x - 15, 16, 2, 24, C_LINE);
    }
    tab_x[2] = x - 10;
    {
        char s1[16], s2[16], s3[16]; int n1, n2, n3;
        n1 = wdec(s1, V.soh); s1[n1++] = '%'; s1[n1] = 0;
        n2 = wdec(s2, V.bars); n2 += scpy(s2 + n2, "/12"); s2[n2] = 0;
        n3 = wfix(s3, V.out10, 1); n3 += scpy(s3 + n3, "°C"); s3[n3] = 0;
        const char *a1 = V.ok5b3 ? s1 : "—", *a2 = V.ok5b3 ? s2 : "—", *a3 = V.ok510 ? s3 : "—";
        int tw = twidth(&f20m, "SOH ") + twidth(&f20m, a1) + 18 + twidth(&f20m, "PASKI ") + twidth(&f20m, a2) + 18
               + twidth(&f20m, "ZEWN ") + twidth(&f20m, a3);
        int x = ZX - 18 - tw; if (x < tab_x[2] + 10) x = tab_x[2] + 10;
        x = text(&f20m, x, 16, "SOH ", C_GREY, C_BLACK); x = text(&f20m, x, 16, a1, C_TEXT, C_BLACK) + 18;
        x = text(&f20m, x, 16, "PASKI ", C_GREY, C_BLACK); x = text(&f20m, x, 16, a2, C_TEXT, C_BLACK) + 18;
        x = text(&f20m, x, 16, "ZEWN ", C_GREY, C_BLACK); text(&f20m, x, 16, a3, C_TEXT, C_BLACK);
    }
    frame(ZX, ZY, 128, 38, 2, C_GREY);
    text(&f20m, ZX + (128 - twidth(&f20m, "Zamknij")) / 2, ZY + 6, "Zamknij", C_GREY, C_BLACK);
    fill(18, 50, W - 36, 2, C_LINE);
}

static void render_bat(void);
static void render_12v(void);
static void sset(char *d, const char *s);
static void render(void)
{
    fill(0, 0, W, H, C_BLACK);
    naglowek();
    if (g_strona) render_12v(); else render_bat();
    if (!g_tab) text(&f13, 18, 462, "BRAK TABELI CAN", C_RED2, C_BLACK);
}

static void render_bat(void)
{
    char b[64], c[64]; int n, x;

    /* SoC, GID, kWh */
    int maxg = V.soh ? GID_NEW * V.soh / 100 : GID_NEW;
    int use = V.gids - GID_RESERVE; if (use < 0) use = 0;
    int usemax = maxg - GID_RESERVE; if (usemax < 1) usemax = 1;
    int soc = use * 100 / usemax; if (soc > 100) soc = 100;
    text(&f15, 30, 100, "SoC ≈", C_GREY, C_BLACK);
    n = wdec(b, soc); b[n] = 0;
    x = text(&f100, 84, 52, V.ok5b3 ? b : "--", C_WHITE, C_BLACK);
    text(&f48m, x + 6, 92, "%", C_WHITE, C_BLACK);
    n = wdec(b, use); b[n] = 0; x = text(&f30m, 30, 168, b, C_TEXT, C_BLACK);
    x = text(&f15, x + 6, 182, "GID", C_GREY, C_BLACK) + 26;
    n = wfix(b, use * GID_WH / 10, 2); b[n] = 0; x = text(&f30m, x, 168, b, C_TEXT, C_BLACK);
    text(&f15, x + 6, 182, "kWh", C_GREY, C_BLACK);

    /* pasek z progami (skala: GID użytkowe 0..usemax) */
    int bx = 30, by = 220, bw = 476, bh = 34;
    fill(bx, by, bw, bh, C_BOX); frame(bx, by, bw, bh, 2, C_BORD);
    fill(bx + 2, by + 2, (bw - 4) * use / usemax, bh - 4, C_GREEN);
    int xl = bx + bw * (GID_LBW - GID_RESERVE) / usemax, xv = bx + bw * (GID_VLBW - GID_RESERVE) / usemax;
    fill(xl, by - 6, 3, bh + 12, C_AMBER); fill(xv, by - 6, 3, bh + 12, C_RED);
    text(&f13, bx, by + bh + 6, "0", C_GREY, C_BLACK);
    text(&f13, xv - 14, by + bh + 6, "VLBW", C_RED2, C_BLACK);
    text(&f13, xl - 10, by + bh + 6, "LBW", C_AMBER, C_BLACK);
    n = wdec(b, usemax); b[n] = 0; text(&f13, bx + bw - twidth(&f13, b), by + bh + 6, b, C_GREY, C_BLACK);

    /* do LBW / VLBW (km z bieżącej jazdy, inaczej 6 km/kWh) */
    int km = (V.ok5c5 && trip_odo0 >= 0) ? V.odo - trip_odo0 : 0;
    int used_wh = (trip_gid0 >= 0) ? (trip_gid0 - V.gids) * GID_WH : 0;
    int eff100 = (km >= 2 && used_wh > 0) ? km * 100000 / used_wh : 600;   /* km/kWh * 100 */
    for (int k = 0; k < 2; k++) {
        int thr = k ? GID_VLBW : GID_LBW, dg = V.gids - thr; if (dg < 0) dg = 0;
        int y = 300 + k * 30;
        x = text(&f20m, 30, y, k ? "do VLBW " : "do LBW  ", k ? C_RED2 : C_AMBER, C_BLACK);
        n = wdec(b, dg); n += scpy(b + n, " GID · "); n += wfix(b + n, dg * GID_WH / 10, 2); n += scpy(b + n, " kWh · "); b[n] = 0;
        x = text(&f20m, x, y, b, C_TEXT, C_BLACK);
        n = wdec(c, dg * GID_WH * eff100 / 100000); n += scpy(c + n, " km"); c[n] = 0;
        text(&f26m, x, y - 4, c, C_WHITE, C_BLACK);
    }

    /* od startu auta (prawa kolumna) */
    {
        int tx = 520, y = 66;
        text(&f13, tx, y, "OD STARTU AUTA", C_GREY, C_BLACK); y += 20;
        /* z baterii: ubytek GID (pewne, ±1 GID); napęd i odzysk: moc z 0x260; reszta = ogrzewanie,
         * klima, światła, 12 V (z baterii - napęd netto) */
        int pos_wh10 = (int)(e_pos_ws / 36000), neg_wh10 = (int)(e_neg_ws / 36000);
        int bat_wh10 = used_wh > 0 ? used_wh / 10 : 0;
        int res_wh10 = bat_wh10 - (pos_wh10 - neg_wh10); if (res_wh10 < 0 || !bat_wh10) res_wh10 = 0;
        static const char *ET[4] = { "z baterii (GID)", "napęd", "odzysk", "ogrzewanie i reszta" };
        const int EV[4] = { bat_wh10, pos_wh10, neg_wh10, res_wh10 };
        for (int i = 0; i < 4; i++) {
            n = wfix(b, EV[i], 2); n += scpy(b + n, " kWh"); b[n] = 0;
            text(&f20m, tx, y, b, i == 0 ? C_WHITE : i == 2 ? C_GREEN : C_TEXT, C_BLACK);
            text(&f13, tx + 150, y + 6, ET[i], C_GREY, C_BLACK);
            y += 28;
        }
        y += 6;
        n = wdec(b, km); n += scpy(b + n, " km"); b[n] = 0; x = text(&f20m, tx, y, b, C_TEXT, C_BLACK);
        n = wfix(c, eff100 / 10, 1); n += scpy(c + n, " km/kWh"); c[n] = 0;
        text(&f20m, x + 24, y, c, (km >= 2 && used_wh > 0) ? C_TEXT : C_DIM, C_BLACK); y += 34;
        n = scpy(b, "pakiet "); n += wfix(b + n, V.temp10, 1); n += scpy(b + n, "°C"); b[n] = 0;
        text(&f20m, tx, y, V.ok5b3 ? b : "pakiet —", C_TEXT, C_BLACK);
    }

    /* ładowanie: zamiast pasków mocy (napęd stoi) - moc teraz i średnia, przybyło, czas */
    if (V.chg) {
        static const char *RL[4] = { "", "AC 110 V", "AC", "CHAdeMO" };
        u32 now = CE0(GetTickCount);
        int pt = lad_teraz(now), ps = lad_srednio(now);
        x = text(&f22b, 18, 376, "ŁADOWANIE", C_GREEN, C_BLACK);
        text(&f22b, x + 14, 376, RL[V.chg & 3], C_TEXT, C_BLACK);
        static const char *LB[4] = { "MOC TERAZ", "ŚREDNIO", "PRZYBYŁO", "CZAS" };
        int dg = L.t0 && V.gids > L.g0 ? V.gids - L.g0 : 0;
        u32 sek = L.t0 ? (now - L.t0) / 1000 : 0;
        for (int i = 0; i < 4; i++) {
            int bx = 18 + i * 196;
            text(&f13, bx, 410, LB[i], C_GREY, C_BLACK);
            if (i < 2) { int p = i ? ps : pt; if (p >= 0) { n = wfix(b, p, 1); n += scpy(b + n, " kW"); b[n] = 0; } else sset(b, "—"); }
            else if (i == 2) { n = scpy(b, "+"); n += wfix(b + n, dg * GID_WH / 10, 2); n += scpy(b + n, " kWh"); b[n] = 0; }
            else { n = wdec(b, sek / 60); n += scpy(b + n, " min"); b[n] = 0; }
            text(&f26m, bx, 428, b, i == 0 ? C_WHITE : C_TEXT, C_BLACK);
        }
        return;
    }
    /* trzy paski: napęd / dostępna moc, odzysk / dostępny odzysk, klima / 7 kW */
    {
        int pk = g_pkw10 > 0 ? g_pkw10 : 0, rk = g_pkw10 < 0 ? -g_pkw10 : 0;      /* 0,1 kW */
        const char *LB[3] = { "NAPĘD", "ODZYSK", "KLIMA / OGRZEW." };
        int val[3] = { pk, rk, V.klima100 / 10 };                                 /* 0,1 kW */
        int max[3] = { V.avail * 10, V.regen * 10, 70 };
        for (int i = 0; i < 3; i++) {
            int bx = 18 + i * 260, bw = 244, by = 432, bh = 24;
            int pr = max[i] > 0 ? val[i] * 100 / max[i] : 0; if (pr > 100) pr = 100;
            text(&f13, bx, 374, LB[i], C_GREY, C_BLACK);
            n = wfix(b, val[i], 1); n += scpy(b + n, " kW"); b[n] = 0;
            int okv = i == 2 ? V.ok510 : V.ok260;
            x = text(&f22b, bx, 392, okv ? b : "—", C_TEXT, C_BLACK);
            n = wdec(c, pr); c[n++] = '%'; c[n] = 0;
            if (okv) text(&f20m, bx + bw - twidth(&f20m, c), 394, c, C_TEXT, C_BLACK);
            u16 kol = 0xbdf7;                                                     /* neutralny */
            if (i == 0 && pr >= 90) kol = C_AMBER;
            if (i == 1 && val[1] > 0) kol = C_GREEN;
            if (i == 2 && pr >= 70) kol = C_AMBER;
            fill(bx, by, bw, bh, C_BOX); frame(bx, by, bw, bh, 1, C_BORD);
            if (okv) fill(bx + 1, by + 1, (bw - 2) * pr / 100, bh - 2, kol);
            n = scpy(c, "z "); n += wfix(c + n, max[i], 1); n += scpy(c + n, " kW"); c[n] = 0;
            text(&f13, bx + bw - twidth(&f13, c), 374, c, C_DIM, C_BLACK);
        }
    }
}

/* ---------------- ekran 12 V ---------------- */
static void sset(char *d, const char *s) { d[scpy(d, s)] = 0; }
static int wv(char *d, int cv, int dec) { int n = wfix(d, dec == 1 ? (cv + 5) / 10 : cv, dec); n += scpy(d + n, " V"); d[n] = 0; return n; }
static u16 kol_start(int v) { return !v ? C_DIM : v < A.c.start_alarm ? C_RED2 : v < A.c.start_uwaga ? C_AMBER : C_TEXT; }
static void render_12v(void)
{
    char b[64]; int n, x;
    static const char *SN[6] = { "BRAK DANYCH", "BEZ ŁADOWANIA", "ŁADOWANIE", "PODTRZYMANIE", "ZA NISKIE", "PRZEPIĘCIE" };
    static const char *SO[6] = { "brak ramki 0x625 z CAN", "przetwornica DC-DC nie pracuje (przed READY)",
        "przetwornica DC-DC ładuje akumulator", "naładowany, DC-DC trzyma napięcie",
        "DC-DC nie nadąża albo nie ładuje", "napięcie za wysokie" };
    const char *so = SO[A.stan];
    if (A.stan == AKU_BEZ && A.faza == 1) so = "READY: czeka na ładowanie z DC-DC";
    if (A.stan == AKU_BEZ && A.faza == 2) so = "po wyłączeniu READY";
    u16 kv = A.stan == AKU_LADUJE || A.stan == AKU_PODTRZ ? C_GREEN : A.stan >= AKU_NISKO ? C_RED : A.stan == AKU_BEZ ? C_WHITE : C_GREY;

    text(&f15, 30, 66, "AKUMULATOR 12 V", C_GREY, C_BLACK);
    n = wfix(b, (A.v + 5) / 10, 1); b[n] = 0;
    x = text(&f100, 24, 80, A.v ? b : "--", kv, C_BLACK);
    text(&f48m, x + 8, 122, "V", kv, C_BLACK);
    text(&f26m, 30, 200, SN[A.stan], kv == C_WHITE ? C_TEXT : kv, C_BLACK);
    text(&f15, 30, 236, so, C_GREY, C_BLACK);
    if (A.alarmy) {
        static const char *AL[5] = { "słaby na starcie", "rozładowany na starcie", "DC-DC nie ładuje", "za niskie w READY", "przepięcie" };
        n = scpy(b, "ostrzeżenie: ");
        for (int i = 4; i >= 0; i--) if (A.alarmy & (1 << i)) { n += scpy(b + n, AL[i]); break; }
        b[n] = 0; text(&f15, 30, 260, b, A.alarmy & ~AL_START_UWAGA ? C_RED2 : C_AMBER, C_BLACK);
    }

    /* to uruchomienie */
    int tx = 520, y = 66;
    text(&f13, tx, y, "TO URUCHOMIENIE", C_GREY, C_BLACK); y += 22;
    static const char *RL[3] = { "przed READY", "szczyt ładowania", "podtrzymanie po" };
    for (int i = 0; i < 3; i++) {
        text(&f13, tx, y + 6, RL[i], C_GREY, C_BLACK);
        u16 k = C_TEXT;
        if (i == 0) { if (A.v_start) wv(b, A.v_start, 2); else sset(b, "—"); k = kol_start(A.v_start); }
        else if (i == 1) { if (A.v_szczyt) wv(b, A.v_szczyt, 2); else sset(b, "—"); }
        else if (A.t_podtrz) { n = wdec(b, A.t_podtrz / 60); n += scpy(b + n, " min "); n += wdec(b + n, A.t_podtrz % 60); n += scpy(b + n, " s"); b[n] = 0; }
        else sset(b, A.faza == 1 && A.v_szczyt >= A.c.ladowanie_min ? "w toku" : "—");
        text(&f20m, tx + 132, y, b, k, C_BLACK);
        y += 28;
    }
    /* ostatnie starty: słupki napięcia przed READY (poprzednie + to) */
    y += 6;
    text(&f13, tx, y, "OSTATNIE STARTY (PRZED READY)", C_GREY, C_BLACK);
    {
        short v[NSTART + 1]; int k = 0, sum = 0;
        for (int i = 0; i < st_n; i++) v[k++] = st_v[i];
        if (A.v_start && A.faza >= 1) v[k++] = A.v_start;
        if (k > NSTART) { for (int i = 0; i < NSTART; i++) v[i] = v[i + k - NSTART]; k = NSTART; }
        int by = y + 20, bh = 70, bw = 22, lo = 1100, hi = 1250;
        for (int i = 0; i < k; i++) {
            int vv = v[i] < lo ? lo : v[i] > hi ? hi : v[i];
            int hh = (vv - lo) * bh / (hi - lo); if (hh < 2) hh = 2;
            fill(tx + i * (bw + 3), by + bh - hh, bw, hh, i == k - 1 && A.v_start && A.faza >= 1 ? 0xbdf7 : C_BORD);
            sum += v[i];
        }
        int yu = by + bh - (A.c.start_uwaga - lo) * bh / (hi - lo);
        if (yu > by && yu < by + bh) {
            for (int i = 0; i < NSTART * (bw + 3) - 3; i += 6) fill(tx + i, yu, 3, 2, C_AMBER);
        }
        if (k) { n = scpy(b, "średnio "); n += wv(b + n, sum / k, 2); n += scpy(b + n, " · "); n += wdec(b + n, k); b[n] = 0; }
        else sset(b, "brak zapisanych startów");
        x = text(&f13, tx, by + bh + 6, b, C_TEXT, C_BLACK);
        n = scpy(b, "- - próg "); n += wv(b + n, A.c.start_uwaga, 1); text(&f13, x + 14, by + bh + 6, b, C_AMBER, C_BLACK);
    }

    /* wykres od startu radia: 11..15 V */
    {
        int gx = 70, gy = 300, gw = 700, gh = 140, lo = 1100, hi = 1500;
        frame(gx, gy, gw, gh, 1, C_LINE);
        for (int v = 1200; v < hi; v += 100) {
            int yy = gy + gh - (v - lo) * gh / (hi - lo);
            fill(gx + 1, yy, gw - 2, 1, C_LINE);
            n = wdec(b, v / 100); n += scpy(b + n, " V"); b[n] = 0;
            text(&f13, gx - 8 - twidth(&f13, b), yy - 8, b, C_GREY, C_BLACK);
        }
        int yn = gy + gh - (A.c.niskie - lo) * gh / (hi - lo);
        for (int i = 0; i < gw - 2; i += 8) fill(gx + 1 + i, yn, 4, 1, C_AMBER);
        if (A.wn > 1) {
            int px = -1, py = 0;
            for (int i = 0; i < A.wn; i++) {
                int v = A.w[i] < lo ? lo : A.w[i] > hi ? hi : A.w[i];
                int xx = gx + 2 + i * (gw - 4) / (AKU_NW - 1), yy = gy + gh - 1 - (v - lo) * (gh - 2) / (hi - lo);
                if (px >= 0) {                          /* odcinek: schodek pionowy + poziomy, 2 px */
                    int y0 = py < yy ? py : yy, y1 = py < yy ? yy : py;
                    fill(xx - 1, y0, 2, y1 - y0 + 2, C_TEXT); fill(px, py, xx - px + 1, 2, C_TEXT);
                }
                px = xx; py = yy;
            }
        }
        u32 sek = (A.t_last - A.t0) / 1000;
        n = scpy(b, "od startu radia · "); n += wdec(b + n, sek / 60); n += scpy(b + n, " min"); b[n] = 0;
        text(&f13, gx + gw - twidth(&f13, b), gy + gh + 6, b, C_GREY, C_BLACK);
        text(&f13, gx, gy + gh + 6, "- - - próg za niskiego w READY", C_AMBER, C_BLACK);
    }
}

/* ---------------- płaszczyzna ---------------- */
static u32 s8[NSAVE], sdppr, sdptsr;
static volatile u32 mydppr, navdppr;    /* navdppr: ostatni układ nawigacji (bez naszej płaszczyzny) */
static volatile u32 fix_dppr, fix_pl, fix_reg;
#define NFOR 8
static volatile u32 g_for[NFOR][2], g_forw;   /* próbki obcych zapisów: (co, wartość) */
#define DPTSR 0x11004                   /* bit n-1 = 1: płaszczyzna n idzie do drugiego toru (DS2), nie na nasz ekran */
#define MYNIB (0x8 | (MYPL - 1))
static u32 strip_me(u32 v)              /* usuń nasz kubełek z DPPR, zachowaj kolejność reszty */
{
    u32 o = 0; int k = 0;
    for (int i = 0; i < 8; i++) { u32 nb = (v >> (i * 4)) & 0xf; if (nb == MYNIB) continue; o |= nb << (k * 4); k++; }
    return o;
}
static u32 with_me(u32 nav) { return (strip_me(nav) << 4) | MYNIB; }
static void sample(u32 what, u32 val) { if (!g_visible) return; u32 i = g_forw; if (i < NFOR) { g_for[i][0] = what; g_for[i][1] = val; g_forw = i + 1; } }
static void plane_regs(u32 dsa)         /* wpisz tylko to, co się różni; PnMR na końcu, bez gaszenia */
{
    static const u16 off[] = { 0x04, 0x10, 0x14, 0x18, 0x1c, 0x30, 0x34, 0x08, 0x90 };
    const u32 val[] = { W, W, H, 0, 0, 0, 0, 0xff, 0 };
    for (int i = 0; i < 9; i++) if (PL(MYPL, off[i]) != val[i]) { sample(0x500 | off[i], PL(MYPL, off[i])); PL(MYPL, off[i]) = val[i]; fix_reg++; }
    if (PL(MYPL, 0x20) != fbphys[0] && PL(MYPL, 0x20) != fbphys[1]) { sample(0x520, PL(MYPL, 0x20)); PL(MYPL, 0x20) = dsa; fix_reg++; }
    if (PL(MYPL, 0x00) != 0x4001) { sample(0x500, PL(MYPL, 0x00)); PL(MYPL, 0x00) = 0x4001; fix_reg++; }
}
static void plane_show(void)
{
    for (int i = 0; i < NSAVE; i++) s8[i] = PL(MYPL, i * 4);
    sdppr = R(DPPR); navdppr = strip_me(sdppr);
    sdptsr = R(DPTSR);
    PL(MYPL, 0x20) = g_front;
    plane_regs(g_front);
    R(DPTSR) = sdptsr & ~(1u << (MYPL - 1));
    mydppr = with_me(navdppr);
    R(DPPR) = mydppr;
}
static void plane_hide(void)
{
    R(DPPR) = navdppr;                   /* aktualny układ nawigacji, nie ten sprzed otwarcia */
    R(DPTSR) = sdptsr;
    for (int i = NSAVE - 1; i >= 0; i--) PL(MYPL, i * 4) = s8[i];
}
static u32 keeper(void *arg)                 /* pilnuje, żeby nasza płaszczyzna była na wierzchu */
{
    CE(SetKMode, 1);                         /* tryb jądra jest per wątek: bez tego dostęp do DU = wyjątek */
    for (;;) {
        if (g_want && !g_visible && !(R(DPPR) & 0x8)) {   /* nawigacja pokazuje kamerę: poczekaj */
            if (!g_camdu) { g_camdu = 1; g_ncamdu++; }
            g_camhid = 1; g_want = 0;
        }
        if (g_camdu && !g_visible && (R(DPPR) & 0x8)) {   /* kamera zgasła: wróć */
            g_camdu = 0; g_ncamdu++;
            if (g_camhid && !g_cam) { g_camhid = 0; if (g_ready) g_want = 1; }
        }
        if (g_want != g_visible) {               /* pokaż/ukryj tutaj: wysoki priorytet, bez wyścigu z rysowaniem */
            if (g_want) { plane_show(); g_visible = 1; g_nshow++; g_tshow = CE0(GetTickCount); }
            else { g_visible = 0; plane_hide(); g_nhide++; }
        }
        if (g_visible) {
            u32 d = R(DPPR);
            if (d != mydppr) {
                /* nawigacja robi odczyt-zmiana-zapis wybranych poziomów (zwykle najwyższego = jej P1):
                 * przenieś tylko zmienione pozycje do JEJ układu (przesuniętego o jeden poziom pod nami) */
                sample(0x18, d);
                u32 mask = 0;
                for (int i = 0; i < 8; i++) if (((d ^ mydppr) >> (i * 4)) & 0xf) mask |= 0xfu << (i * 4);
                navdppr = (navdppr & ~mask) | (d & mask);
                mydppr = with_me(navdppr); R(DPPR) = mydppr; fix_dppr++;
                if (!(navdppr & 0x8)) {          /* nawigacja przełączyła się na obraz kamery */
                    g_camdu = 1; g_ncamdu++; g_camhid = 1; g_hidewhy = 0x68000000; g_want = 0;
                    g_visible = 0; plane_hide(); g_nhide++;
                }
            }
            if (R(DPTSR) & (1u << (MYPL - 1))) { sample(0x11004, R(DPTSR)); R(DPTSR) &= ~(1u << (MYPL - 1)); }
            u32 c = fix_reg;
            if (PL(MYPL, 0x20) != g_front) PL(MYPL, 0x20) = g_front;   /* przełączenie bufora */
            plane_regs(g_front);
            if (fix_reg != c) fix_pl++;
        }
        CE(Sleep, 1);
    }
    return 0;
}

/* ---------------- przycisk ---------------- */
static void hook_evh(u32 ctx, u32 id)
{
    u32 tnow = CE0(GetTickCount);
    static u32 lid, lt;
    if ((g_visible || tnow - g_tshow < 3000) && (id != lid || tnow - lt > 2000)) {   /* bez powtórzeń tego samego */
        u32 w = g_evw; g_evl[w % NEVL][0] = tnow; g_evl[w % NEVL][1] = id; g_evw = w + 1; lid = id; lt = tnow;
    }
    /* zaraz po pokazaniu (1,5 s) inne zdarzenia nie chowają ekranu: jedno naciśnięcie / start nawigacji
     * potrafi wysłać kilka zdarzeń, a ekran znikał od razu i trzeba było naciskać kilka razy */
    u32 swiezy = g_visible && tnow - g_tshow < 1500;
    if (EV_CAMON && id == EV_CAMON) {             /* wsteczny: obraz z kamery ma pierwszeństwo */
        g_cam = 1; g_ncam++;
        if (g_want) { g_want = 0; g_camhid = 1; }
        if (g_ev) CE(EventModify, g_ev, 3);
    } else if (EV_CAMOFF && id == EV_CAMOFF) {     /* koniec cofania: wróć, jeśli ekran był otwarty */
        g_cam = 0; g_ncam++;
        if (g_camhid) { g_camhid = 0; if (g_ready) g_want = 1; }
        if (g_ev) CE(EventModify, g_ev, 3);
    }
    if (EV_KOM0 && id >= EV_KOM0 && id <= EV_KOM1) {          /* komunikat: ustąp na chwilę */
        if (g_want || g_chwila) { g_want = 0; g_chwila = 1; g_tchw = tnow; g_nchw++; if (g_ev) CE(EventModify, g_ev, 3); }
    } else if (EV_KOMK0 && id >= EV_KOMK0 && id <= EV_KOMK1 && g_chwila) {   /* komunikat zgasł: wróć */
        g_chwila = 0; g_nchw++; if (g_ready && !g_cam && !g_camdu) g_want = 1; if (g_ev) CE(EventModify, g_ev, 3);
    }
    for (int i = 0; i < 3; i++)
        if (EV_INNE[i] && id == EV_INNE[i] && id != EV_RANGE && !swiezy) { g_camhid = 0; if (g_want) { g_want = 0; g_hidewhy = id; g_nhw++; if (g_ev) CE(EventModify, g_ev, 3); } }
    if (g_tryb && id == EV_RANGE) {}                /* z autostartu: przycisk przełącza przez drugą kopię (WBBAT_PRZELACZ) */
    else if (EV_HWK0 && id >= EV_HWK0 && id <= EV_HWK1 && id != EV_RANGE
        && id != EV_HWK0 + 4 && id != EV_HWK0 + 5 && id != EV_HWK0 + 6 && !swiezy) {      /* COMMON_OPERATION, DAY_NIGHT, ENTER */
        g_camhid = 0; if (g_want) { g_want = 0; g_hidewhy = id; g_nhw++; if (g_ev) CE(EventModify, g_ev, 3); }
    }
    if (EV_RANGE && id == EV_RANGE && !g_tryb) {
        u32 t = CE0(GetTickCount);
        u32 acc = (t - g_lastacc > 400);         /* odbicia liczone od ostatniego PRZYJĘTEGO naciśnięcia */
        if (acc) { g_lastacc = t; if (g_cam) g_camhid ^= 1; else if (g_ready) g_want ^= 1; if (g_ev) CE(EventModify, g_ev, 3); }   /* przy kamerze tylko zapamiętaj; SetEvent: obudź worker */
        u32 w = g_keyw; { g_keyt[w % KEYLOG] = t; g_keyacc[w % KEYLOG] = acc; g_keyw = w + 1; }
    }
    const u32 a[4] = { ctx, id, 0, 0 };
    ce_call((void *)orig_evh, 2, a);
}
/* procedura okna AUIAPP (Navi): przy otwartym ekranie dotyk jest nasz ("Zamknij" w prawym górnym rogu) */
static u32 aui_hook(u32 hwnd, u32 msg, u32 wp, u32 lp)
{
    if (g_visible && msg >= 0x200 && msg <= 0x202) {
        if (msg == 0x201) { g_tapx = lp & 0xffff; g_tapy = lp >> 16; g_tap = 1; if (g_ev) CE(EventModify, g_ev, 3); }
        return 0;
    }
    return CE(CallWindowProcW, g_auiold, hwnd, msg, wp, lp);
}
static void install_hook(void)
{
    u32 ss = CE(LoadLibraryW, U(L"ScreenState.dll"));
    u32 evh = ss ? CE(GetProcAddressW, ss, U(L"?EventHandler@StateContext@ScreenState@HCXFC@@QAAXH@Z")) : 0;
    u32 old = 0; CE(VirtualProtect, U(IAT_EVENTHANDLER), 4, 0x04, U(&old));
    orig_evh = *IAT_EVENTHANDLER;
    char b[80]; int n;
    if (evh && orig_evh == evh) { *IAT_EVENTHANDLER = U(hook_evh); n = scpy(b, "hook ok"); }
    else if (evh && orig_evh) {      /* slot podmienił już inny ekran (ładowarki): jego funkcja woła oryginał */
        *IAT_EVENTHANDLER = U(hook_evh); n = scpy(b, "hook ok (za innym programem "); n += whex(b + n, orig_evh, 8); b[n++] = ')'; }
    else { n = scpy(b, "hook FAILED "); n += whex(b + n, orig_evh, 8); b[n++] = ' '; n += whex(b + n, evh, 8); orig_evh = 0; }
    line(b, n);
}

/* ---------------- akumulator 12 V: konfiguracja, historia, sygnały ---------------- */
static int rdtxt(const WCHAR *p, char *b, int max, int tail)   /* tail: ostatnie `max` bajtów */
{
    u32 f = CE(CreateFileW, U(p), 0x80000000, 1, 0, 3, 0x80, 0);
    if (f == 0xFFFFFFFF) return -1;
    if (tail) { u32 sz = CE(SetFilePointer, f, 0, 0, 2); CE(SetFilePointer, f, sz > (u32)max ? sz - max : 0, 0, 0); }
    u32 rd = 0; CE(ReadFile, f, U(b), max, U(&rd), 0); CE(CloseHandle, f);
    b[rd < (u32)max ? rd : (u32)max - 1] = 0; return rd;
}
static int cv_of(const char *p)            /* "11.5" / "11,5" / "1150" -> setne wolta */
{
    int v = 0, f = 0, d = 0;
    while (*p >= '0' && *p <= '9') v = v * 10 + *p++ - '0';
    if (*p == '.' || *p == ',') { p++; while (*p >= '0' && *p <= '9' && d < 2) { f = f * 10 + *p++ - '0'; d++; } }
    while (d < 2) { f *= 10; d++; }
    return v >= 100 ? v : v * 100 + f;
}
static void aku_start(u32 now)
{
    aku_cfg c = AKU_DOMYSLNE;
    static char b[1024];
    if (rdtxt(L"\\SystemSD\\wb12v.cfg", b, sizeof(b), 0) > 0) {
        for (char *p = b; *p; ) {
            char *e = p; while (*e && *e != '\n') e++;
            char *v = p; while (v < e && *v != '=') v++;
            if (*v == '=' && p[0] != '#') {
                int k = v - p; v++;
                #define K(n) (k == (int)sizeof(n) - 1 && !sncmp(p, n, k))
                if (K("start_uwaga")) c.start_uwaga = cv_of(v);
                else if (K("start_alarm")) c.start_alarm = cv_of(v);
                else if (K("ladowanie_min")) c.ladowanie_min = cv_of(v);
                else if (K("czas_ladowania")) c.czas_ladowania = cv_of(v) / 100 * 1000;
                else if (K("niskie")) c.niskie = cv_of(v);
                else if (K("wysokie")) c.wysokie = cv_of(v);
                else if (K("skala")) c.skala = cv_of(v) / 100;
                #undef K
            }
            p = *e ? e + 1 : e;
        }
        if (c.skala < 50 || c.skala > 200) c.skala = 100;
        if (c.czas_ladowania < 10000) c.czas_ladowania = 10000;
    }
    aku_init(&A, &c, now);
    /* historia: ostatnie starty z \SystemSD\WB12V.TXT ("... start=1162 ...") */
    if (rdtxt(L"\\SystemSD\\WB12V.TXT", b, sizeof(b), 1) > 0)
        for (char *p = b; *p; p++)
            if (!sncmp(p, "start=", 6)) {
                int v = cv_of(p + 6);
                if (v > 800 && v < 1600) { if (st_n == NSTART) { for (int i = 1; i < NSTART; i++) st_v[i - 1] = st_v[i]; st_n--; } st_v[st_n++] = v; }
            }
    g_ev12a = CE(CreateEventW, 0, 1, 0, U(L"WB12V_ALERT"));
    g_ev12d = CE(CreateEventW, 0, 1, 0, U(L"WB12V_DANE"));
}
static int d2(char *d, int v) { d[0] = '0' + v / 10 % 10; d[1] = '0' + v % 10; return 2; }
static void aku_po_kroku(u32 now)
{
    char b[120]; int n;
    if (A.stan != g_stan12) {
        static const char *SN[6] = { "brak", "bez", "laduje", "podtrz", "nisko", "wysoko" };
        n = scpy(b, "12V "); n += scpy(b + n, SN[A.stan]); b[n++] = ' '; n += wdec(b + n, A.v); line(b, n);
        g_stan12 = A.stan;
    }
    if (A.nowe) {
        if (g_visible) g_strona = 1;     /* ekran otwarty: pokaż od razu kartę 12 V */
        g_seq12++;
        u32 sk = A.c.skala ? A.c.skala : 100, v16 = (A.al_v * 16 + sk / 2) / sk; if (v16 > 255) v16 = 255;
        if (g_ev12a) CE(SetEventData, g_ev12a, ((g_seq12 & 0xffff) << 16) | ((u32)A.al_kod << 8) | v16);
        n = scpy(b, "12V alarm "); n += wdec(b + n, A.al_kod); b[n++] = ' '; n += wdec(b + n, A.al_v); line(b, n);
    }
    if (g_ev12d) CE(SetEventData, g_ev12d, aku_paczka(&A));
    /* zapis startu: 3 min po READY (szczyt ładowania już znany) */
    if (!g_hist_zap && A.faza == 1 && now - A.t_ready >= 180000 && A.v_start) {
        g_hist_zap = 1;
        u16 st[8]; CE(GetLocalTime, U(st));
        n = wdec(b, st[0]); b[n++] = '-'; n += d2(b + n, st[1]); b[n++] = '-'; n += d2(b + n, st[3]); b[n++] = ' ';
        n += d2(b + n, st[4]); b[n++] = ':'; n += d2(b + n, st[5]);
        n += scpy(b + n, " start="); n += wdec(b + n, A.v_start); n += scpy(b + n, " szczyt="); n += wdec(b + n, A.v_szczyt);
        n += scpy(b + n, " alarmy="); n += wdec(b + n, A.alarmy); b[n++] = '\r'; b[n++] = '\n';
        u32 f = CE(CreateFileW, U(L"\\SystemSD\\WB12V.TXT"), 0x40000000, 1, 0, 4, 0x80, 0);
        if (f != 0xFFFFFFFF) { u32 wr; CE(SetFilePointer, f, 0, 0, 2); CE(WriteFile, f, U(b), n, U(&wr), 0); CE(CloseHandle, f); }
        line(b, n - 2);
    }
}

/* ---------------- główna pętla ---------------- */
static u32 worker(void *arg)
{
    char b[96]; int n;
    /* jedna kopia: z autostartu (wbbat.dll) i z przycisku (wbN.dll) to dwa moduły; druga tylko przełącza pierwszą */
    g_przel = CE(CreateEventW, 0, 0, 0, U(L"WBBAT_PRZELACZ"));
    if (g_przel && CE0(GetLastError) == 183) {
        CE(EventModify, g_przel, 3); CE(CloseHandle, g_przel);
        CE(FreeLibraryAndExitThread, U(g_hinst), 0);
        return 0;
    }
    CE(SetKMode, 1);
    u16 st[8]; CE(GetLocalTime, U(st));
    n = scpy(b, "=== WB leafspy start "); n += wdec(b + n, st[0]); b[n++] = '-'; n += wdec(b + n, st[1]); b[n++] = '-';
    n += wdec(b + n, st[3]); b[n++] = ' '; n += wdec(b + n, st[4]); b[n++] = ':'; n += wdec(b + n, st[5]); line(b, n);
    u32 ms[8] = { 32 }; CE(GlobalMemoryStatus, U(ms));
    { u32 sz = 0x01000000; while (sz < ms[2] && sz < 0x10000000u) sz <<= 1; g_ramhi = RAM_LO + sz; }
    u32 t0 = CE0(GetTickCount);
    g_tab = find_table();
    n = scpy(b, "table phys="); n += whex(b + n, g_tab, 8); n += scpy(b + n, " scan_ms="); n += wdec(b + n, CE0(GetTickCount) - t0); line(b, n);
    { u32 p[14] = { 0x086a, 0x01cd81e4, 0x0068, 0x0067, 0, 0, 0, 0x086a, 0x0878, 0, 0x1e5, 0x1ed, 0xed1, 0xed5 };
      int np = self_params(g_hinst, p, 14); EV_RANGE = p[0]; IAT_EVENTHANDLER = (volatile u32 *)p[1]; EV_CAMON = p[2]; EV_CAMOFF = p[3];
      EV_INNE[0] = p[4]; EV_INNE[1] = p[5]; EV_INNE[2] = p[6]; EV_HWK0 = p[7]; EV_HWK1 = p[8]; g_tryb = p[9];
      if (np > 10) { EV_KOM0 = p[10]; EV_KOM1 = p[11]; EV_KOMK0 = p[12]; EV_KOMK1 = p[13]; } }
    n = scpy(b, "toggle event 0x"); n += whex(b + n, EV_RANGE, 3); line(b, n);
    n = scpy(b, "camera events 0x"); n += whex(b + n, EV_CAMON, 3); n += scpy(b + n, " 0x"); n += whex(b + n, EV_CAMOFF, 3); line(b, n);
    install_hook();
    aku_start(CE0(GetTickCount));
    /* ekran po uruchomieniu: autostart przychodzi przy pierwszym zdarzeniu interfejsu, okno Navi
     * i płaszczyzna P5 mogą jeszcze nie być gotowe - czekaj do 60 s */
    for (int i = 0; g_tryb && i < 120; i++) {
        if (CE(FindWindowW, U(L"AUIAPP"), 0) && PL(1, 0x10) == W && PL(1, 0x14) == H && !(PL(MYPL, 0x00) & 0x3)) {
            n = scpy(b, "start: nawigacja gotowa po ms="); n += wdec(b + n, i * 500); line(b, n); break;
        }
        CE(Sleep, 500);
    }
    g_aui = CE(FindWindowW, U(L"AUIAPP"), 0);
    if (g_aui) g_auiold = CE(SetWindowLongW, g_aui, (u32)-4, U(aui_hook));
    line(g_auiold ? "touch ok" : "touch NOT available", g_auiold ? 8 : 19);
    int duok = PL(1, 0x10) == W && PL(1, 0x14) == H && !(PL(MYPL, 0x00) & 0x3);   /* P5 ustawiona przez nawigację, ale wyłączona */
    if (duok) {
        u32 phys = 0;
        u32 va = CE(AllocPhysMem, W * H * 2 * 2, 0x04 | 0x200, 0, 0, U(&phys));
        if (va && phys) { fbphys[0] = phys & 0x1ffffff0u; fbphys[1] = (phys + W * H * 2) & 0x1ffffff0u; }
        else duok = 0;
    }
    line(duok ? "display ok" : "display NOT available (P5 busy or DU mismatch)", duok ? 10 : 47);
    {
        static const u32 regs[] = { 0x00, 0x18, 0x11000, 0x11004, 0x11008, 0x11020, 0x11024, 0x10000, 0x10004, 0x30000, 0x30018 };
        for (int i = 0; i < 11; i++) { n = scpy(b, "DU+"); n += whex(b + n, regs[i], 5); b[n++] = '='; n += whex(b + n, R(regs[i]), 8); line(b, n); }
    }
    lflush();
    g_ev = CE(CreateEventW, 0, 0, 0, 0);
    u32 h = CE(CreateThread, 0, 0, U(keeper), 0, 0, 0);
    if (h) { u32 r = CE(CeSetThreadPriority, h, 150); CE(CloseHandle, h); n = scpy(b, "keeper prio150 r="); n += wdec(b + n, r); line(b, n); }
    if (duok) {                                  /* pierwszy obraz, potem pokaż (pierwsze naciśnięcie) */
        u32 tr = CE0(GetTickCount);
        cur = 0; fb = (volatile u16 *)(0xa0000000u | fbphys[0]); render(); g_front = fbphys[0]; cur = 1;
        n = scpy(b, "render_ms="); n += wdec(b + n, CE0(GetTickCount) - tr); line(b, n);
        g_ready = 1; g_want = 1;
    }
    u32 tdata = 0, tflush = 0, it = 0, keyr = 0, nshow = 0, nhide = 0, wasvis = 0, ncam = 0;
    for (;;) {
        u32 now = CE0(GetTickCount);
        int redraw = 0;
        if (g_tab) {                             /* całkowanie mocy co 50 ms */
            u32 a = g_tab + 1 * STRIDE;          /* rekord 0x260 */
            if (rd32(a) == 0x260 && rd32(a + 4)) {
                const unsigned char *d = (const unsigned char *)(0xa0000000u | (a + 8));
                int raw = ((d[2] << 8) | d[3]) >> 4, u = raw - P_ZERO;
                if (raw == 0 || raw >= 0xff0 || u < -500 || u > 700) u = 0;   /* pusta / nieważna ramka (0xfff0) */
                g_pkw10 = u * P_MW_PER_UNIT / 100;
                u32 dt = p_last_t ? now - p_last_t : 0; if (dt > 500) dt = 0;
                int e = u * P_MW_PER_UNIT * (int)dt;           /* W*ms, |e| < 50 mln */
                if (e > 0) { e_pos_rem += e; e_pos_ws += e_pos_rem / 1000; e_pos_rem %= 1000; }
                else if (e < 0) { e_neg_rem -= e; e_neg_ws += e_neg_rem / 1000; e_neg_rem %= 1000; }
            }
            u32 dk = p_last_t ? now - p_last_t : 0; if (dk > 500) dk = 0;
            p_last_t = now;
            if (V.ok510 && dk) { e_kli_rem += V.klima100 * 10 * (int)dk; e_kli_ws += e_kli_rem / 1000; e_kli_rem %= 1000; }
            static u32 tfast;
            if (now - tfast >= 100 && fb_tot < 20u * 1024 * 1024) {
                tfast = now;
                u32 a260 = 0, a510 = 0;
                for (int r = 0; r < NREC; r++) { u32 aa = g_tab + r * STRIDE, id = rd32(aa); if (id == 0x260) a260 = aa; else if (id == 0x510) a510 = aa; }
                char *q = fb_l + fb_n; int k = wdec(q, now - t0); q[k++] = ' ';
                k += whex(q + k, a260 ? rd32(a260 + 8) : 0, 8); q[k++] = ' ';
                k += whex(q + k, a510 ? rd32(a510 + 8) : 0, 8); q[k++] = ' ';
                k += wdec(q + k, V.gids); q[k++] = '\r'; q[k++] = '\n';
                fb_n += k;
                if (fb_n > (int)sizeof(fb_l) - 64) {
                    u32 f = CE(CreateFileW, U(L"\\SystemSD\\WBFAST.TXT"), 0x40000000, 1, 0, 4, 0x80, 0);
                    if (f != 0xFFFFFFFF) { u32 wr; CE(SetFilePointer, f, 0, 0, 2); CE(WriteFile, f, U(fb_l), fb_n, U(&wr), 0); CE(CloseHandle, f); }
                    fb_tot += fb_n; fb_n = 0;
                }
            }
        }
        if (g_tab && now - tdata >= 1000) { read_table(now, t0, (it++ % 30) == 0); aku_po_kroku(now); tdata = now; redraw = 1; }
        if (g_tap) {
            g_tap = 0;
            if (g_tapx >= ZX - 4 && g_tapx < ZX + 132 && g_tapy < ZY + 46) { g_want = 0; g_chwila = 0; }   /* Zamknij */
            else if (g_tapy < 56 && (int)g_tapx >= tab_x[0] && (int)g_tapx < tab_x[2]) {      /* karty */
                u32 s = (int)g_tapx >= tab_x[1] ? 1 : 0;
                if (s != g_strona) { g_strona = s; redraw = 1; }
            }
        }
        if (g_chwila && now - g_tchw > KOM_MAX) {          /* koniec komunikatu bez zdarzenia */
            g_chwila = 0; if (g_ready && !g_cam && !g_camdu) g_want = 1;
            line("komunikat: powrot po czasie", 27);
        }
        { static u32 nchw; if (g_nchw != nchw) { nchw = g_nchw; line(g_chwila ? "komunikat nawigacji - ekran ustepuje" : "komunikat zgasl - ekran wraca", g_chwila ? 36 : 29); } }
        if (g_przel && !CE(WaitForSingleObject, g_przel, 0)) {
            if (g_chwila) { g_chwila = 0; g_want = 1; } else
            if (g_cam || g_camdu) g_camhid ^= 1; else if (g_ready) g_want ^= 1;
            n = scpy(b, "przycisk -> "); n += scpy(b + n, g_cam || g_camdu ? "kamera, zapamietane" : g_want ? "pokaz" : "schowaj"); line(b, n);
        }
        { static u32 ncd, nhw; static u32 evr;
          if (g_ncamdu != ncd) { ncd = g_ncamdu; n = scpy(b, g_camdu ? "kamera (DPPR) - ekran czeka" : "kamera (DPPR) zgasla"); line(b, n); }
          if (g_nhw != nhw) { nhw = g_nhw; n = scpy(b, "schowany przez zdarzenie 0x"); n += whex(b + n, g_hidewhy, 3); line(b, n); }
          while (evr != g_evw) { u32 i = evr % NEVL; n = scpy(b, "zdarzenie 0x"); n += whex(b + n, g_evl[i][1], 3); n += scpy(b + n, " t="); n += wdec(b + n, g_evl[i][0]); line(b, n); evr++; } }
        if (g_nshow != nshow) { nshow = g_nshow; n = scpy(b, "show P"); b[n++] = '0' + MYPL; n += scpy(b + n, " DPPR="); n += whex(b + n, mydppr, 8); n += scpy(b + n, " nav="); n += whex(b + n, navdppr, 8); line(b, n); }
        if (g_ncam != ncam) { ncam = g_ncam; n = scpy(b, g_cam ? "camera on" : "camera off"); n += scpy(b + n, g_camhid ? " (ekran ukryty)" : ""); line(b, n); }
        if (g_nhide != nhide) { nhide = g_nhide; n = scpy(b, "hide DPPR="); n += whex(b + n, navdppr, 8); line(b, n); }
        if (g_visible && !wasvis) { redraw = 1; tdata = now; }   /* świeże dane zaraz po otwarciu */
        wasvis = g_visible;
        while (keyr != g_keyw) {
            u32 i = keyr % KEYLOG;
            n = scpy(b, "key t="); n += wdec(b + n, g_keyt[i]); n += scpy(b + n, g_keyacc[i] ? " ok" : " odbicie"); line(b, n); keyr++;
        }
        if (redraw && g_visible) {               /* rysuj w niewidocznym buforze, potem przełącz */
            fb = (volatile u16 *)(0xa0000000u | fbphys[cur]);
            render();
            g_front = fbphys[cur];               /* keeper przełączy */
            cur ^= 1;
            g_tdraw = CE0(GetTickCount) - now;
        }
        if (now - tflush >= 2000) {
            if (g_visible && (fix_dppr || fix_pl)) {
                n = scpy(b, "fix dppr="); n += wdec(b + n, fix_dppr); n += scpy(b + n, " p5="); n += wdec(b + n, fix_pl);
                n += scpy(b + n, " draw_ms="); n += wdec(b + n, g_tdraw); line(b, n);
                fix_dppr = fix_pl = 0;
            }
            for (u32 i = 0; i < g_forw && i < NFOR; i++) {
                if (g_for[i][0] == 0xffffffff) continue;
                n = scpy(b, "obcy "); n += whex(b + n, g_for[i][0], 5); b[n++] = '='; n += whex(b + n, g_for[i][1], 8); line(b, n);
                g_for[i][0] = 0xffffffff;
            }
            if (g_forw >= NFOR && (it % 30) == 0) g_forw = 0;   /* nowe próbki mniej więcej co pół minuty */
            lflush(); tflush = now;
        }
        if (g_ev) CE(WaitForSingleObject, g_ev, 50); else CE(Sleep, 50);   /* przycisk budzi od razu */
    }
    return 0;
}

int DllMain(void *hinst, u32 reason, void *reserved)
{
    if (reason == 1 && !g_started) { g_started = 1; g_hinst = hinst; u32 h = CE(CreateThread, 0, 0, U(worker), 0, 0, 0); if (h) CE(CloseHandle, h); }
    return 1;
}
