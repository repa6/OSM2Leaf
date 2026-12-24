/* ladowarki_siec.h - stan na żywo dla ekranu ładowarek (dołączany do ladowarki.c).
 *
 * Przez modem TCU (RAS jak w alerty.c) i HTTPS (tls.c + BearSSL):
 *   - EIPA /ajax/nearest/<szer>/<dł>/30: 30 najbliższych baz z co najmniej jednym wolnym punktem
 *     (ok. 3 KB). Baza z katalogu bliżej niż ostatnia z listy, a nie na liście: "brak wolnych";
 *   - Elocity /ad-hoc/chargers w prostokącie ok. 35 x 35 km (klucz API z \SystemSD\WBLAD.KEY, ok. 20 KB):
 *     stan każdego portu (wolny, zajęty, wyłączony), dopasowanie do katalogu po położeniu (do 80 m);
 *   - szczegóły stacji EIPA po dotknięciu: /ajax/pool_html/<id> (10-35 KB): wolne i zajęte punkty, ceny teraz.
 * Tylko przy otwartym ekranie: pierwsze pobranie zaraz po otwarciu, potem co 3 min, po błędzie co minutę.
 * Modem: jest połączenie (CARWINGS, alerty) - używa go i nie rozłącza; inaczej dzwoni wpisem RAS nawigacji
 * i po pobraniu się rozłącza. */
#include "siec.h"
IMPORT(RasEnumConnections); IMPORT(RasGetConnectStatus); IMPORT(RasEnumEntries); IMPORT(RasGetEntryDialParams);
IMPORT(RasDial); IMPORT(RasHangUp); IMPORT(GetSystemTime); IMPORT(CeGenRandom);
IMPORT(WS2__WSAStartup); IMPORT(WS2__socket); IMPORT(WS2__connect); IMPORT(WS2__send); IMPORT(WS2__recv);
IMPORT(WS2__closesocket); IMPORT(WS2__gethostbyname); IMPORT(WS2__WSAGetLastError); IMPORT(WS2__setsockopt);
IMPORT(WS2__ioctlsocket); IMPORT(WS2__select);

#define ST_NIEZNANY 0
#define ST_WOLNE 1
#define ST_BRAK_WOLNYCH 2
#define ST_ZAJETE 3
#define ST_NIECZYNNA 4
static u8 *g_st;                                  /* stan na rekord katalogu */
static volatile u32 g_siec, g_siec_t, g_siec_hm;  /* 0 brak, 1 pobieram, 2 ok, 3 błąd; tick i godzina ostatniego ok */
static char g_klucz[96]; static int g_mak;        /* klucz Elocity z karty */
static volatile int g_szsel = -1, g_szstan;       /* szczegóły: rekord, 0 brak, 1 pobieram, 2 ok, 3 błąd */
static volatile int g_szw, g_szz; static volatile u32 g_szac = BRAK_CENY, g_szdc = BRAK_CENY, g_szhm;
static volatile u32 g_chce_szcz, g_chce_odsw;
static char g_rx[100 * 1024];
/* log sieci: osobny plik, zapis od razu (wątek sieci może utknąć w gnieździe; wtedy widać, na czym) */
static void siec_txt(const char *s)
{
    static char b[160]; int n = 0;
    u32 t = CE0(GetTickCount) / 100; char tb[12]; int tn = wdec(tb, t / 10); b[n++] = '['; for (int i = 0; i < tn; i++) b[n++] = tb[i]; b[n++] = '.'; b[n++] = '0' + t % 10; b[n++] = ']'; b[n++] = ' ';
    while (*s && n < 150) b[n++] = *s++;
    b[n++] = '\r'; b[n++] = '\n';
    u32 f = CE(CreateFileW, U(L"\\SystemSD\\WBLAD.NET"), 0x40000000, 1, 0, 4, 0x80, 0);
    if (f != 0xFFFFFFFF) { u32 wr; CE(SetFilePointer, f, 0, 0, 2); CE(WriteFile, f, U(b), n, U(&wr), 0); CE(CloseHandle, f); }
}
static void siec_log(const char *s, int v) { char b[120]; int n = scpy(b, s); b[n++] = ' '; n += wdec(b + n, v); b[n] = 0; siec_txt(b); }

/* ----- platforma dla tls.c ----- */
static struct { char host[32]; u32 ip; } g_dns[4];      /* adresy z poprzednich zapytań (DNS przez modem bywa wolny) */
static u32 resolve(const char *host)
{
    for (int i = 0; i < 4; i++) { int k = 0; while (host[k] && host[k] == g_dns[i].host[k]) k++; if (!host[k] && !g_dns[i].host[k] && g_dns[i].ip) return g_dns[i].ip; }
    char b[64]; int n = scpy(b, "DNS "); n += scpy(b + n, host); b[n] = 0; siec_txt(b);
    u32 he = CE(WS2__gethostbyname, U(host));
    if (!he) { siec_log("DNS blad", CE0(WS2__WSAGetLastError)); return 0; }
    u32 *list = *(u32 **)(he + 12);
    u32 ip = list && list[0] ? *(u32 *)list[0] : 0;
    for (int i = 0; i < 4; i++) if (!g_dns[i].ip) { int k = 0; while (host[k] && k < 31) { g_dns[i].host[k] = host[k]; k++; } g_dns[i].host[k] = 0; g_dns[i].ip = ip; break; }
    return ip;
}
int siec_polacz(const char *host, int port)
{
    u32 addr = resolve(host); if (!addr) return -1;
    u32 s = CE(WS2__socket, 2, 1, 6);
    if (s == 0xFFFFFFFF) return -1;
    u32 tv = 25000; CE(WS2__setsockopt, s, 0xFFFF, 0x1006, U(&tv), 4); CE(WS2__setsockopt, s, 0xFFFF, 0x1005, U(&tv), 4);
    u16 sa[8]; for (int i = 0; i < 8; i++) sa[i] = 0;
    sa[0] = 2; sa[1] = (u16)(((port & 0xff) << 8) | (port >> 8)); sa[2] = addr & 0xFFFF; sa[3] = addr >> 16;
    /* connect z limitem czasu: bez tego zerwane połączenie modemu potrafi zawiesić wątek */
    u32 nb = 1; CE(WS2__ioctlsocket, s, 0x8004667E, U(&nb));         /* FIONBIO */
    u32 r = CE(WS2__connect, s, U(sa), 16);
    if (r && CE0(WS2__WSAGetLastError) != 10035) { siec_log("connect blad", CE0(WS2__WSAGetLastError)); CE(WS2__closesocket, s); return -1; }   /* WSAEWOULDBLOCK */
    if (r) {
        u32 fw[2] = { 1, s }, fe[2] = { 1, s }, tvs[2] = { 20, 0 };
        u32 k = CE(WS2__select, 0, 0, U(fw), U(fe), U(tvs));
        if (k == 0 || k == 0xFFFFFFFF || fw[0] == 0) { siec_log("connect: brak odpowiedzi", k); CE(WS2__closesocket, s); return -1; }
    }
    nb = 0; CE(WS2__ioctlsocket, s, 0x8004667E, U(&nb));
    siec_txt("polaczono");
    return (int)s;
}
int siec_wyslij(int fd, const void *b, int n) { return (int)CE(WS2__send, (u32)fd, U(b), n, 0); }
int siec_odbierz(int fd, void *b, int n) { return (int)CE(WS2__recv, (u32)fd, U(b), n, 0); }
void siec_zamknij(int fd) { CE(WS2__closesocket, (u32)fd); }
static u32 dni_od_1970(int y, int m, int d)        /* kalendarz gregoriański (Howard Hinnant) */
{
    y -= m <= 2; int era = y / 400, yoe = y - era * 400;
    int doy = (153 * (m + (m > 2 ? -3 : 9)) + 2) / 5 + d - 1, doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    return (u32)(era * 146097 + doe - 719468);
}
void siec_czas(unsigned *dni, unsigned *sek)
{
    u16 t[8]; CE(GetSystemTime, U(t));
    int y = t[0], m = t[1], d = t[3];
    *sek = t[4] * 3600 + t[5] * 60 + t[6];
    if (y < 2024 && g_data[4] == '-') {            /* zegar radia w 2007 (bez łatki zegara): data katalogu */
        y = (g_data[0] - '0') * 1000 + (g_data[1] - '0') * 100 + (g_data[2] - '0') * 10 + (g_data[3] - '0');
        m = (g_data[5] - '0') * 10 + (g_data[6] - '0'); d = (g_data[8] - '0') * 10 + (g_data[9] - '0');
        *sek = 43200;
    }
    *dni = dni_od_1970(y, m, d) + 719528;
}
void siec_losowe(unsigned char *b, int n)
{
    CE(CeGenRandom, n, U(b));
    u32 t = CE0(GetTickCount) ^ (u32)g_lat ^ ((u32)g_lon << 7);
    for (int i = 0; i < n; i++) { t = t * 1103515245u + 12345u; b[i] ^= (u8)(t >> 16); }
}

void siec_krok(const char *opis) { siec_txt(opis); }

/* ----- modem ----- */
#define RAS_CONNECTED 0x2000
static u32 net_up(u32 *nasze)
{
    static u32 con[52 / 4 * 8]; u32 cb = sizeof(con), cnt = 0; *nasze = 0;
    con[0] = 52;
    if (!CE(RasEnumConnections, U(con), U(&cb), U(&cnt)))
        for (u32 i = 0; i < cnt && i < 8; i++) {
            static u32 st[304 / 4]; st[0] = 304;
            if (!CE(RasGetConnectStatus, con[i * 13 + 1], U(st)) && st[1] == RAS_CONNECTED) { siec_txt("modem: jest polaczenie"); return con[i * 13 + 1]; }
        }
    static u32 ent[48 / 4 * 4]; ent[0] = 48; cb = sizeof(ent); cnt = 0;
    if (CE(RasEnumEntries, 0, 0, U(ent), U(&cb), U(&cnt)) || !cnt) { siec_txt("modem: brak wpisu RAS"); return 0; }
    static u32 dp[1464 / 4]; for (u32 k = 0; k < 1464 / 4; k++) dp[k] = 0;
    dp[0] = 1464; WCHAR *w = (WCHAR *)((char *)dp + 4); const WCHAR *nm = (const WCHAR *)((char *)ent + 4);
    for (int k = 0; k < 20 && nm[k]; k++) w[k] = nm[k];
    u32 pw = 0; CE(RasGetEntryDialParams, 0, U(dp), U(&pw));
    u32 t = CE0(GetTickCount), h = 0, r = CE(RasDial, 0, 0, U(dp), 0, 0, U(&h));
    if (r) { siec_log("modem: RasDial blad", r); if (h) CE(RasHangUp, h); return 0; }
    siec_log("modem: RasDial ms", CE0(GetTickCount) - t);
    *nasze = 1; return h;
}

/* ----- odczyt odpowiedzi ----- */
static const char *szukaj_s(const char *s, const char *w)
{
    for (; *s; s++) { int k = 0; while (w[k] && s[k] == w[k]) k++; if (!w[k]) return s; }
    return 0;
}
static s32 stopnie(const char *p)                  /* "50.0617" -> 1/512" */
{
    int neg = 0; while (*p == ' ' || *p == '"') p++;
    if (*p == '-') { neg = 1; p++; }
    s32 c = 0; while (*p >= '0' && *p <= '9') c = c * 10 + (*p++ - '0');
    s32 v = c * 1843200;
    if (*p == '.') { p++; s32 sk = 184320; for (int i = 0; i < 6 && *p >= '0' && *p <= '9'; i++, p++, sk /= 10) v += (*p - '0') * sk; }
    return neg ? -v : v;
}
static u32 liczba(const char *p) { u32 v = 0; while (*p == ' ' || *p == '"') p++; while (*p >= '0' && *p <= '9') v = v * 10 + (*p++ - '0'); return v; }
static int stopnie_txt(char *b, s32 v)            /* 1/512" -> "50.0617" */
{
    int n = 0; if (v < 0) { b[n++] = '-'; v = -v; }
    n += wdec(b + n, v / 1843200); b[n++] = '.';
    u32 f = (u32)(v % 1843200) * 10000u / 1843200u;
    b[n++] = '0' + f / 1000; b[n++] = '0' + f / 100 % 10; b[n++] = '0' + f / 10 % 10; b[n++] = '0' + f % 10; b[n] = 0;
    return n;
}
static int najblizszy(s32 la, s32 lo, int max10m)  /* rekord katalogu najbliżej punktu (do max10m*10 m) */
{
    int best = -1; int bd = max10m;
    for (u32 i = 0; i < g_n; i++) {
        s32 dy = g_rec[i].lat - la; if (dy > 20000 || dy < -20000) continue;
        int d = odl_od(&g_rec[i], la, lo, 0);
        if (d >= 0 && d < bd) { bd = d; best = i; }
    }
    return best;
}
static u32 cena_gr(const char *p)                 /* "1.97" albo "1,97" -> 197 */
{
    while (*p == ' ') p++;
    u32 z = 0; while (*p >= '0' && *p <= '9') z = z * 10 + (*p++ - '0');
    u32 g = 0; if (*p == '.' || *p == ',') { p++; if (*p >= '0' && *p <= '9') g = (*p++ - '0') * 10; if (*p >= '0' && *p <= '9') g += *p - '0'; }
    return z * 100 + g;
}

static void eipa_najblizsze(void)
{
    char sc[96]; int n = scpy(sc, "/ajax/nearest/"); n += stopnie_txt(sc + n, g_lat); sc[n++] = '/'; n += stopnie_txt(sc + n, g_lon); n += scpy(sc + n, "/30"); sc[n] = 0;
    int st, k = tls_get("eipa.udt.gov.pl", sc, "X-Requested-With: XMLHttpRequest\r\nAccept: application/json\r\n", g_rx, sizeof g_rx, &st);
    siec_log("EIPA nearest bajty", k); if (k < 0) siec_log("  blad TLS", tls_ostatni_blad);
    if (k <= 0 || st != 200) { siec_log("  HTTP", st); return; }
    u32 dmax = 0; int nw = 0;                         /* odległość ostatniej z listy, w 10 m */
    for (const char *p = g_rx; (p = szukaj_s(p, "\"id\":")); p += 5) {
        u32 id = liczba(p + 5);
        for (u32 i = 0; i < g_n; i++) if (g_rec[i].eipa_id == id) { g_st[i] = ST_WOLNE; nw++; break; }
        const char *d = szukaj_s(p, "\"distance\":");
        if (d) { u32 km = 0, fr = 0; d += 11; while (*d >= '0' && *d <= '9') km = km * 10 + (*d++ - '0'); if (*d == '.') { d++; for (int j = 0; j < 2; j++) fr = fr * 10 + (*d >= '0' && *d <= '9' ? *d++ - '0' : 0); } dmax = km * 100 + fr; }
    }
    if (dmax)
        for (u32 i = 0; i < g_n; i++)
            if (g_rec[i].eipa_id && g_st[i] != ST_WOLNE) { int d = odleglosc(&g_rec[i], 0); if (d >= 0 && (u32)d < dmax) g_st[i] = ST_BRAK_WOLNYCH; }
    siec_log("  wolne bazy z katalogu", nw);
}

static void elocity_prostokat(void)
{
    if (!g_mak) return;
    char sc[200], la0[16], lo0[16], la1[16], lo1[16];
    stopnie_txt(la0, g_lat - 300000); stopnie_txt(lo0, g_lon - 450000); stopnie_txt(la1, g_lat + 300000); stopnie_txt(lo1, g_lon + 450000);
    int n = scpy(sc, "/ad-hoc/chargers?fromLat="); n += scpy(sc + n, la0); n += scpy(sc + n, "&fromLng="); n += scpy(sc + n, lo0);
    n += scpy(sc + n, "&toLat="); n += scpy(sc + n, la1); n += scpy(sc + n, "&toLng="); n += scpy(sc + n, lo1); sc[n] = 0;
    static char hdr[160]; int h = scpy(hdr, "Api-Key: "); h += scpy(hdr + h, g_klucz); h += scpy(hdr + h, "\r\nAccept: application/json\r\n"); hdr[h] = 0;
    int st, k = tls_get("api.elo.city", sc, hdr, g_rx, sizeof g_rx, &st);
    for (int i = 0; i < h; i++) hdr[i] = 0;
    siec_log("Elocity bajty", k); if (k < 0) siec_log("  blad TLS", tls_ostatni_blad);
    if (k <= 0 || st != 200) { siec_log("  HTTP", st); return; }
    int dop = 0, poz = 0;
    const char *p = szukaj_s(g_rx, "\"lat\":");
    while (p) {
        const char *nast = szukaj_s(p + 6, "\"lat\":");
        s32 la = stopnie(p + 6);
        const char *q = szukaj_s(p, "\"lng\":"); s32 lo = q ? stopnie(q + 6) : 0;
        int wol = 0, zaj = 0, wyl = 0, inne = 0, online = 1;
        for (const char *s = p; s && (!nast || s < nast); ) {
            const char *a = szukaj_s(s, "\"state\":\""), *o = szukaj_s(s, "\"is_online\":");
            if (o && (!nast || o < nast) && (!a || o < a)) { online = o[12] == 't'; s = o + 12; continue; }
            if (!a || (nast && a >= nast)) break;
            a += 9;
            if (a[0] == 'A') wol++; else if (a[0] == 'O') zaj++; else if (a[0] == 'D') wyl++; else inne++;
            s = a;
        }
        poz++;
        int r = najblizszy(la, lo, 8);
        if (r >= 0) {
            dop++;
            u8 sv = !online ? ST_NIEZNANY : wol ? ST_WOLNE : (zaj && !inne) ? ST_ZAJETE : (wyl && !zaj && !inne) ? ST_NIECZYNNA : ST_NIEZNANY;
            if (sv != ST_NIEZNANY || g_st[r] == ST_NIEZNANY) g_st[r] = sv;
        }
        p = nast;
    }
    siec_log("  pozycji", poz); siec_log("  dopasowanych do katalogu", dop);
}

static volatile u32 g_siec_od;                     /* początek bieżącego pobierania */
static void aktualizuj(void)
{
    g_siec = 1; g_siec_od = CE0(GetTickCount);
    u32 nasze, h = net_up(&nasze);
    if (!h) { g_siec = 3; return; }
    u32 t = CE0(GetTickCount);
    for (u32 i = 0; i < g_n; i++) g_st[i] = ST_NIEZNANY;
    siec_txt("EIPA nearest...");
    eipa_najblizsze();
    siec_txt("Elocity...");
    elocity_prostokat();
    if (nasze) CE(RasHangUp, h);
    siec_log("stan na zywo ms", CE0(GetTickCount) - t);
    u16 tm[8]; CE(GetLocalTime, U(tm)); g_siec_hm = tm[4] * 60 + tm[5];
    g_siec_t = CE0(GetTickCount); g_siec = 2;
    lflush();
}

static void szczegoly(int sel)
{
    const rec_t *r = &g_rec[sel];
    g_szstan = 1; g_szw = g_szz = 0; g_szac = g_szdc = BRAK_CENY;
    if (!r->eipa_id) { g_szstan = 0; return; }
    u32 nasze, h = net_up(&nasze);
    if (!h) { g_szstan = 3; return; }
    char sc[48]; int n = scpy(sc, "/ajax/pool_html/"); n += wdec(sc + n, r->eipa_id); sc[n] = 0;
    int st, k = tls_get("eipa.udt.gov.pl", sc, "X-Requested-With: XMLHttpRequest\r\nAccept: application/json\r\n", g_rx, sizeof g_rx, &st);
    if (nasze) CE(RasHangUp, h);
    siec_log("EIPA szczegoly bajty", k);
    if (k <= 0 || st != 200) { if (k < 0) siec_log("  blad TLS", tls_ostatni_blad); g_szstan = 3; lflush(); return; }
    for (const char *p = g_rx; (p = szukaj_s(p, "punkt jest ")); p += 11) { if (p[11] == 'w') g_szw++; else if (p[11] == 'z') g_szz++; }
    /* ceny: "Cennik" w sekcji punktu, rodzaj z ostatniego "Mode4-DC" / "Mode3"/"Mode2" przed nim */
    int dc = 0;
    for (const char *p = g_rx; *p; p++) {
        if (p[0] == 'M' && p[1] == 'o' && p[2] == 'd' && p[3] == 'e') dc = p[4] == '4';
        if (p[0] == 'C' && p[1] == 'e' && p[2] == 'n' && p[3] == 'n' && p[4] == 'i' && p[5] == 'k') {
            const char *q = szukaj_s(p, "<small>"); if (!q) break;
            q += 7; while (*q == ' ' || *q == '\\' || *q == 'n' || *q == 'r' || *q == 't') q++;
            if (*q >= '0' && *q <= '9') {
                u32 g = cena_gr(q);
                if (dc) { if (g < g_szdc) g_szdc = g; } else { if (g < g_szac) g_szac = g; }
            }
            p = q;
        }
    }
    u16 tm[8]; CE(GetLocalTime, U(tm)); g_szhm = tm[4] * 60 + tm[5];
    g_szstan = 2;
    lflush();
}

static u32 siec_watek(void *arg)
{
    { u32 wsa[100]; CE(WS2__WSAStartup, 0x0202, U(wsa)); }
    u32 nast = 0;
    for (;;) {
        CE(Sleep, 200);
        if (!g_visible || !g_rec || !g_poszrodlo) continue;
        u32 now = CE0(GetTickCount);
        if (g_chce_szcz) {
            g_chce_szcz = 0;
            int s = g_szsel;
            if (s >= 0) { szczegoly(s); if (g_ev) CE(EventModify, g_ev, 3); }
            continue;
        }
        if (g_chce_odsw || !nast || (int)(now - nast) >= 0) {
            g_chce_odsw = 0;
            if (g_ev) CE(EventModify, g_ev, 3);
            aktualizuj();
            nast = CE0(GetTickCount) + (g_siec == 2 ? 180000 : 60000);
            if (g_ev) CE(EventModify, g_ev, 3);
        }
    }
    return 0;
}
static void siec_start(void)
{
    g_st = (u8 *)CE(VirtualAlloc, 0, (g_n + 0xfff) & ~0xfffu, 0x1000, 0x04);
    if (!g_st) return;
    u32 f = CE(CreateFileW, U(L"\\SystemSD\\WBLAD.KEY"), 0x80000000, 1, 0, 3, 0x80, 0);
    if (f != 0xFFFFFFFF) {
        u32 rd = 0; CE(ReadFile, f, U(g_klucz), sizeof g_klucz - 1, U(&rd), 0); CE(CloseHandle, f);
        while (rd && (g_klucz[rd - 1] == '\r' || g_klucz[rd - 1] == '\n' || g_klucz[rd - 1] == ' ')) rd--;
        g_klucz[rd] = 0; g_mak = rd > 8;
    }
    siec_txt(g_mak ? "=== siec: klucz Elocity jest" : "=== siec: bez klucza Elocity (tylko EIPA)");
    u32 h = CE(CreateThread, 0, 0, U(siec_watek), 0, 0, 0);
    if (h) CE(CloseHandle, h);
}
