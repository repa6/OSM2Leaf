/* obd.c (wb_obd.dll pod przyciskiem) - sonda: czy radio połączy się z klasycznym adapterem OBD (ELM327, SPP)
 * przez Bluetooth, nie rozłączając telefonu. Jedno naciśnięcie = jeden przebieg, log \SystemSD\WBOBD.LOG.
 *
 * Wszystko przez sterownik BT_MGR (BTAn:) tymi samymi IOCTL-ami, których używa fabryczny BT_ENG:
 *   11 0x8019202c StartInquiry {filtr 0..3, czas 1..48 (x1,28 s), ile 1..10}
 *   24 0x80192060 StartSearchService (SDP) {adres 6 B}
 *   13 0x80192034 Bond {adres 6 B, PIN 16 B, -, długość PIN} - BT_MGR zapamiętuje PIN i sam nim odpowiada
 *   16 0x80192040 GetPinReplyDevice -> {adres 6 B, -, wynik} (gdyby trzeba było odpowiedzieć ręcznie)
 *   15 0x8019203c ReplyPin {adres 6 B, PIN 16 B, -, długość, u32 zgoda}
 *   93 0x80192174 DUN rap_connect {adres 6 B}   94 0x80192178 rap_disconnect {adres 6 B}
 * Dane łącza DUN (RFCOMM) idą przez COM8: (BT_Modem.dll). Adres BT: bajty jak w zapisie AA:BB:CC:DD:EE:FF.
 * Zdarzenia BT_MGR: każdy BTAn: to osobna kolejka (GAP, HFP, OPP, PBAP, A2DP, AVRCP, DUN, COM, MISC);
 * kolejka ma jednego czytelnika, więc otwiera się tylko te, których nikt nie trzyma. Te zrzucamy surowo.
 * NIE używamy: wybierania numeru (37), ACC-OFF (2, 3, 121, 122), testów sprzętu (103-105, 123, 124).
 *
 * Plik \SystemSD\WBOBD.TXT (opcjonalny):
 *   1. linia: adres adaptera, np. 00:1D:A5:68:98:8B (bez niego: tylko wyszukiwanie i zrzut zdarzeń)
 *   2. linia: PIN-y do sprawdzenia po przecinku (domyślnie 1234,0000,6789,1111)
 * SPDX-License-Identifier: GPL-3.0-or-later */
#include "ce.h"
IMPORT(CreateThread); IMPORT(CloseHandle); IMPORT(FreeLibraryAndExitThread); IMPORT(Sleep);
IMPORT(CreateFileW); IMPORT(WriteFile); IMPORT(ReadFile); IMPORT(SetFilePointer); IMPORT(DeviceIoControl);
IMPORT(GetLastError); IMPORT(GetLocalTime); IMPORT(GetTickCount); IMPORT(SetCommTimeouts); IMPORT(PurgeComm);
IMPORT(InitializeCriticalSection); IMPORT(EnterCriticalSection); IMPORT(LeaveCriticalSection);

#define BTIO(n) (0x80192000u + 4u * (n))
static void *g_self;
static char lb[16384]; static int ll;
static u32 g_cs[8];
static u32 g_t0;
static volatile int g_stop; static volatile u32 g_zyje[10];
static u32 g_h[10];                       /* BTA1..BTA9, 0xFFFFFFFF = nie otwarty */
static u32 g_io = 0xFFFFFFFF;             /* uchwyt do IOCTL-i (pierwszy otwarty) */
static volatile u32 g_nzd[10];

static int whex(char *d, u32 v, int n) { const char *h = "0123456789abcdef"; for (int i = 0; i < n; i++) d[i] = h[(v >> (4 * (n - 1 - i))) & 15]; return n; }
static int wdec(char *d, u32 v) { char t[12]; int n = 0; do { t[n++] = '0' + v % 10; v /= 10; } while (v); for (int i = 0; i < n; i++) d[i] = t[n - 1 - i]; return n; }
static int scpy(char *d, const char *s) { int n = 0; while (s[n]) { d[n] = s[n]; n++; } return n; }
static void flush(void)
{
    CE(EnterCriticalSection, U(g_cs));
    if (ll) {
        u32 f = CE(CreateFileW, U(L"\\SystemSD\\WBOBD.LOG"), 0x40000000, 1, 0, 4, 0x80, 0);
        if (f != 0xFFFFFFFF) { u32 wr; CE(SetFilePointer, f, 0, 0, 2); CE(WriteFile, f, U(lb), ll, U(&wr), 0); CE(CloseHandle, f); }
        ll = 0;
    }
    CE(LeaveCriticalSection, U(g_cs));
}
static void line(const char *s, int n)
{
    char t[12]; int k = wdec(t, CE0(GetTickCount) - g_t0);
    CE(EnterCriticalSection, U(g_cs));
    if (ll + n + 20 < (int)sizeof(lb)) {
        for (int i = k; i < 7; i++) lb[ll++] = ' ';
        for (int i = 0; i < k; i++) lb[ll++] = t[i];
        lb[ll++] = ' ';
        for (int i = 0; i < n; i++) lb[ll++] = s[i];
        lb[ll++] = '\r'; lb[ll++] = '\n';
    }
    int pelny = ll > (int)sizeof(lb) - 2048;
    CE(LeaveCriticalSection, U(g_cs));
    if (pelny) flush();
}
static void txt(const char *s) { int n = 0; while (s[n]) n++; line(s, n); }
static int bda_txt(char *d, const unsigned char *a)
{
    int n = 0;
    for (int i = 0; i < 6; i++) { if (i) d[n++] = ':'; n += whex(d + n, a[i], 2); }
    return n;
}
/* zrzut bajtów: hex + znaki (nazwy urządzeń widać od razu) */
static void zrzut(const char *pref, const unsigned char *p, int len)
{
    char b[200]; int n;
    for (int o = 0; o < len; o += 32) {
        n = scpy(b, pref); n += scpy(b + n, " +"); n += whex(b + n, o, 3); b[n++] = ' ';
        int k = len - o < 32 ? len - o : 32;
        for (int i = 0; i < k; i++) n += whex(b + n, p[o + i], 2);
        for (int i = k; i < 32; i++) { b[n++] = ' '; b[n++] = ' '; }
        b[n++] = ' ';
        for (int i = 0; i < k; i++) b[n++] = (p[o + i] >= 32 && p[o + i] < 127) ? p[o + i] : '.';
        line(b, n);
    }
}
static u32 ioctl(int nr, const char *co, const void *in, u32 nin, void *out, u32 nout)
{
    char b[120]; int n; u32 got = 0, t = CE0(GetTickCount);
    u32 r = CE(DeviceIoControl, g_io, BTIO(nr), U(in), nin, U(out), nout, U(&got), 0);
    u32 e = r ? 0 : CE0(GetLastError);
    n = scpy(b, "ioctl "); n += wdec(b + n, nr); b[n++] = ' '; n += scpy(b + n, co); n += scpy(b + n, ": r=");
    n += wdec(b + n, r); n += scpy(b + n, " err="); n += wdec(b + n, e); n += scpy(b + n, " got="); n += wdec(b + n, got);
    if (out && nout >= 4) { n += scpy(b + n, " wynik="); n += whex(b + n, ((u32 *)out)[nout >= 12 ? 2 : 0], 8); }
    n += scpy(b + n, " ms="); n += wdec(b + n, CE0(GetTickCount) - t);
    line(b, n);
    return r;
}

/* jeden wątek na otwartą kolejkę: czyta zdarzenia i zrzuca je do logu */
static u32 czytelnik(void *arg)
{
    int i = (int)(u32)arg; static unsigned char bufy[10][512];
    unsigned char *buf = bufy[i];
    char pref[16]; int n = scpy(pref, "  BTA"); pref[n++] = '0' + i; pref[n] = 0;
    while (!g_stop) {
        u32 got = 0;
        u32 r = CE(ReadFile, g_h[i], U(buf), 512, U(&got), 0);
        if (r && got) {
            char b[64]; int k = scpy(b, pref); k += scpy(b + k, " zdarzenie len="); k += wdec(b + k, got); line(b, k);
            zrzut(pref, buf, got > 512 ? 512 : got);
            g_nzd[i]++;
        } else CE(Sleep, 20);
    }
    g_zyje[i] = 0;
    return 0;
}

/* ---------- WBOBD.TXT ---------- */
static unsigned char g_bda[6]; static int g_jest_bda;
static char g_piny[8][17]; static int g_npin;
static int hexc(int c) { return c >= '0' && c <= '9' ? c - '0' : c >= 'a' && c <= 'f' ? c - 'a' + 10 : c >= 'A' && c <= 'F' ? c - 'A' + 10 : -1; }
static void czytaj_cfg(void)
{
    static char t[512]; u32 got = 0;
    u32 f = CE(CreateFileW, U(L"\\SystemSD\\WBOBD.TXT"), 0x80000000, 1, 0, 3, 0x80, 0);
    if (f != 0xFFFFFFFF) { CE(ReadFile, f, U(t), sizeof(t) - 1, U(&got), 0); CE(CloseHandle, f); }
    t[got] = 0;
    int p = 0, k = 0, cyfr = 0, v = -1;
    for (; t[p] && t[p] != '\n'; p++) {       /* 1. linia: 12 cyfr szesnastkowych, separatory dowolne */
        int h = hexc(t[p]);
        if (h < 0) continue;
        if (v < 0) v = h; else { if (k < 6) g_bda[k++] = (unsigned char)(v * 16 + h); v = -1; }
        cyfr++;
    }
    g_jest_bda = (k == 6 && cyfr == 12);
    if (t[p] == '\n') p++;
    int j = 0;
    for (; t[p] && t[p] != '\n' && g_npin < 8; p++) {
        char c = t[p];
        if (c == ',' || c == ';' || c == ' ' || c == '\r') { if (j) { g_piny[g_npin][j] = 0; g_npin++; j = 0; } continue; }
        if (j < 16) g_piny[g_npin][j++] = c;
    }
    if (j && g_npin < 8) { g_piny[g_npin][j] = 0; g_npin++; }
    if (!g_npin) {
        static const char *d[] = { "1234", "0000", "6789", "1111" };
        for (int i = 0; i < 4; i++) { int m = scpy(g_piny[i], d[i]); g_piny[i][m] = 0; }
        g_npin = 4;
    }
}

/* ---------- DUN + ELM327 ---------- */
static int szukaj(const char *s, int n, const char *w)
{
    for (int i = 0; i < n; i++) { int k = 0; while (w[k] && i + k < n && s[i + k] == w[k]) k++; if (!w[k]) return 1; }
    return 0;
}
/* wyślij komendę i czytaj do znaku zachęty '>' (albo do czasu); odpowiedź do logu */
static int elm(u32 c, const char *cmd, int ms)
{
    static char r[300]; int n = 0; u32 wr = 0;
    char b[360]; int k;
    CE(PurgeComm, c, 0x0c);                    /* PURGE_TXCLEAR | PURGE_RXCLEAR */
    u32 ok = CE(WriteFile, c, U(cmd), (u32)scpy(b, cmd), U(&wr), 0);
    u32 e = ok ? 0 : CE0(GetLastError);
    u32 t = CE0(GetTickCount);
    while (ok && wr && CE0(GetTickCount) - t < (u32)ms && n < (int)sizeof(r) - 1) {
        u32 got = 0;
        if (CE(ReadFile, c, U(r + n), sizeof(r) - 1 - n, U(&got), 0) && got) { n += got; if (szukaj(r, n, ">")) break; }
    }
    k = scpy(b, "  elm '");
    for (int i = 0; cmd[i] && cmd[i] != '\r'; i++) b[k++] = cmd[i];
    k += scpy(b + k, "' zapis="); k += wdec(b + k, ok ? wr : 0);
    if (e) { k += scpy(b + k, " err="); k += wdec(b + k, e); }
    k += scpy(b + k, " odp(");
    k += wdec(b + k, n); k += scpy(b + k, "): ");
    for (int i = 0; i < n && k < (int)sizeof(b) - 2; i++) b[k++] = r[i] == '\r' || r[i] == '\n' ? '|' : (r[i] >= 32 && r[i] < 127 ? r[i] : '.');
    line(b, k);
    return n > 0 && (szukaj(r, n, "ELM") || szukaj(r, n, "OK") || szukaj(r, n, ">"));
}
static int test_dun(const char *opis)
{
    char b[80]; int n; u32 out[2] = { 0xFFFFFFFF, 0 };
    n = scpy(b, "--- DUN / ELM327: "); n += scpy(b + n, opis); line(b, n);
    ioctl(93, "DUN rap_connect", g_bda, 6, out, 4);
    flush();
    int jest = 0;
    u32 c = 0xFFFFFFFF;
    for (int proba = 0; proba < 5 && !jest; proba++) {
        CE(Sleep, 2000);
        if (c == 0xFFFFFFFF) {
            c = CE(CreateFileW, U(L"COM8:"), 0xC0000000u, 0, 0, 3, 0, 0);
            n = scpy(b, "  COM8: "); if (c == 0xFFFFFFFF) { n += scpy(b + n, "otwarcie NIE err="); n += wdec(b + n, CE0(GetLastError)); }
            else n += scpy(b + n, "otwarty");
            line(b, n);
            if (c == 0xFFFFFFFF) continue;
            u32 to[5] = { 50, 0, 300, 0, 1000 };   /* ReadInterval, ReadMult, ReadConst, WriteMult, WriteConst */
            CE(SetCommTimeouts, c, U(to));
        }
        jest = elm(c, "ATZ\r", 2500);
        flush();
    }
    if (jest) {
        txt("  ADAPTER ODPOWIADA");
        elm(c, "ATE0\r", 1500); elm(c, "ATI\r", 1500); elm(c, "AT@1\r", 1500); elm(c, "ATRV\r", 1500);
        elm(c, "ATSP0\r", 1500); elm(c, "0100\r", 6000); elm(c, "ATDP\r", 1500);
    } else txt("  brak odpowiedzi adaptera");
    if (c != 0xFFFFFFFF) CE(CloseHandle, c);
    ioctl(94, "DUN rap_disconnect", g_bda, 6, out, 4);
    flush();
    return jest;
}

static u32 worker(void *arg)
{
    char b[120]; int n; u16 st[8];
    CE(InitializeCriticalSection, U(g_cs));
    g_t0 = CE0(GetTickCount);
    CE(GetLocalTime, U(st));
    n = scpy(b, "=== WB obd "); n += wdec(b + n, st[0]); b[n++] = '-'; n += wdec(b + n, st[1]); b[n++] = '-';
    n += wdec(b + n, st[3]); b[n++] = ' '; n += wdec(b + n, st[4]); b[n++] = ':'; n += wdec(b + n, st[5]); line(b, n);
    czytaj_cfg();
    n = scpy(b, "adapter: "); if (g_jest_bda) n += bda_txt(b + n, g_bda); else n += scpy(b + n, "brak w WBOBD.TXT (tylko wyszukiwanie)");
    n += scpy(b + n, "  PIN-y:"); for (int i = 0; i < g_npin; i++) { b[n++] = ' '; n += scpy(b + n, g_piny[i]); }
    line(b, n);

    /* kolejki zdarzeń: otwieramy te, które są wolne */
    for (int i = 1; i <= 9; i++) {
        WCHAR nm[6] = { 'B', 'T', 'A', (WCHAR)('0' + i), ':', 0 };
        g_h[i] = CE(CreateFileW, U(nm), 0xC0000000u, 3, 0, 3, 0, 0);
        n = scpy(b, "BTA"); b[n++] = '0' + i; n += scpy(b + n, ": ");
        if (g_h[i] == 0xFFFFFFFF) { n += scpy(b + n, "zajety/blad err="); n += wdec(b + n, CE0(GetLastError)); }
        else { n += scpy(b + n, "otwarty"); if (g_io == 0xFFFFFFFF) g_io = g_h[i]; }
        line(b, n);
    }
    if (g_io == 0xFFFFFFFF) { txt("brak dostepu do BT_MGR - koniec"); goto koniec; }
    for (int i = 1; i <= 9; i++)
        if (g_h[i] != 0xFFFFFFFF) { g_zyje[i] = 1; u32 h = CE(CreateThread, 0, 0, U(czytelnik), (u32)i, 0, 0); if (h) CE(CloseHandle, h); else g_zyje[i] = 0; }
    flush();

    /* 1. wyszukiwanie (ok. 10 s) */
    txt("--- wyszukiwanie urzadzen");
    { unsigned char in[4] = { 0, 8, 10, 0 }; u32 out = 0xFFFFFFFF; ioctl(11, "StartInquiry", in, 3, &out, 4); }
    for (int s = 0; s < 14; s++) { CE(Sleep, 1000); flush(); }

    if (!g_jest_bda) { txt("wpisz adres adaptera do WBOBD.TXT, zeby sprawdzic parowanie i polaczenie"); goto koniec; }

    /* 2. usługi adaptera (SDP) */
    txt("--- uslugi adaptera (SDP)");
    { u32 out = 0xFFFFFFFF; ioctl(24, "StartSearchService", g_bda, 6, &out, 4); }
    for (int s = 0; s < 8; s++) { CE(Sleep, 1000); flush(); }

    /* 3. może już sparowany (poprzedni przebieg) */
    if (test_dun("bez parowania (moze juz sparowany)")) goto koniec;

    /* 4. parowanie z kolejnymi PIN-ami, po każdym próba połączenia */
    for (int p = 0; p < g_npin; p++) {
        n = scpy(b, "--- parowanie, PIN "); n += scpy(b + n, g_piny[p]); line(b, n);
        unsigned char in[28]; for (int i = 0; i < 28; i++) in[i] = 0;
        for (int i = 0; i < 6; i++) in[i] = g_bda[i];
        int dl = scpy((char *)in + 6, g_piny[p]); in[23] = (unsigned char)dl;
        u32 out = 0xFFFFFFFF;
        ioctl(13, "Bond", in, 24, &out, 4);
        /* do 25 s: gdyby radio pytało o PIN (BT_MGR zwykle odpowiada sam PIN-em z Bond), odpowiedz */
        int odp = 0;
        for (int t = 0; t < 250; t++) {
            u32 pr[3] = { 0, 0, 0xFFFFFFFF }; u32 got = 0;
            u32 r = CE(DeviceIoControl, g_io, BTIO(16), 0, 0, U(pr), 12, U(&got), 0);
            const unsigned char *a = (const unsigned char *)pr;
            int nasz = r && a[0] == g_bda[0] && a[1] == g_bda[1] && a[2] == g_bda[2] && a[3] == g_bda[3] && a[4] == g_bda[4] && a[5] == g_bda[5];
            if (nasz && !odp) {
                n = scpy(b, "  radio pyta o PIN, odpowiadam "); n += scpy(b + n, g_piny[p]); line(b, n);
                ((u32 *)in)[6] = 1;
                u32 o2 = 0xFFFFFFFF; ioctl(15, "ReplyPin", in, 28, &o2, 4);
                odp = 1;
            }
            CE(Sleep, 100);
            if (t % 10 == 9) flush();
        }
        if (test_dun("po parowaniu")) {
            n = scpy(b, "WYNIK: adapter dziala, PIN "); n += scpy(b + n, g_piny[p]); line(b, n);
            goto koniec;
        }
    }
    txt("WYNIK: zaden PIN nie dal polaczenia (zobacz zdarzenia wyzej)");

koniec:
    g_stop = 1;
    { int zyja = 1;
      for (int t = 0; t < 60 && zyja; t++) { zyja = 0; for (int i = 1; i <= 9; i++) zyja |= g_zyje[i]; if (zyja) CE(Sleep, 50); }
      for (int i = 1; i <= 9; i++) {
          if (g_h[i] == 0xFFFFFFFF) continue;
          n = scpy(b, "BTA"); b[n++] = '0' + i; n += scpy(b + n, ": zdarzen "); n += wdec(b + n, g_nzd[i]);
          if (g_zyje[i]) n += scpy(b + n, " (czytanie wisi)");
          line(b, n);
          CE(CloseHandle, g_h[i]);
      }
      for (int t = 0; t < 40 && zyja; t++) { zyja = 0; for (int i = 1; i <= 9; i++) zyja |= g_zyje[i]; if (zyja) CE(Sleep, 50); }
      txt("=== koniec");
      flush();
      if (zyja) return 0;                  /* wątek czytający jeszcze żyje: DLL zostaje w pamięci */
    }
    CE(FreeLibraryAndExitThread, U(g_self), 0);
    return 0;
}
int DllMain(void *hinst, u32 reason, void *reserved)
{
    if (reason == 1) { g_self = hinst; u32 h = CE(CreateThread, 0, 0, U(worker), 0, 0, 0); if (h) CE(CloseHandle, h); }
    return 1;
}
