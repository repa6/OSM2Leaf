/* czas.c (wbczas.dll) - zegar z GPS bez błędu 2007 (przepełnienie licznika tygodni GPS), tylko z karty.
 *
 * Odbiornik GPS w QY7 podaje datę 1024 tygodnie wstecz (10-bitowy numer tygodnia): w 2026 radio ma
 * rok 2007. Sterownik navdrv.dll przy każdej ramce daty z odbiornika woła SetSystemTime (funkcja
 * 0x03cf4988 w NK1 pamięci radia, 0x039e4988 w obrazie B karty - ten sam kod), więc zegar systemowy,
 * timery ładowania i klimatyzacji oraz daty w logach są z 2007.
 *
 * Co robi: wb_start.dll rejestruje ten plik jako sterownik (RegisterDevice "WBC"), więc menedżer
 * urządzeń ładuje go do swojego procesu - tego, w którym działa navdrv.dll. WBC_Init:
 *   1. szuka w ROM funkcji navdrv ustawiającej czas po sygnaturze (pierwsze 64 B kodu), najpierw pod
 *      znanymi adresami, potem przeszukując obszar modułów ROM;
 *   2. z jej kodu (+0x8a: mov.l @(disp,pc),r3; jsr @r3) czyta adres pośrednika importu, a z pośrednika
 *      (mov.l @(disp,pc),r0; mov.l @r0,r0; jmp @r0) adres pozycji SetSystemTime w tabeli importów navdrv
 *      (sekcja danych w RAM, np. 0x01fac070);
 *   3. sprawdza, że ta pozycja wskazuje SetSystemTime z coredll, i dopiero wtedy wpisuje tam naszą
 *      funkcję. Nic poza tym jednym słowem w RAM nie jest zmieniane; bez karty radio działa po staremu.
 * Nasza funkcja: data sprzed 2019 -> +1024 tygodnie (do skutku, na kolejne przepełnienia), potem
 * prawdziwe SetSystemTime. Log: \SystemSD\wbczas.log (start, znalezione adresy, pierwsze poprawki).
 * Gdy coś się nie zgadza (inny kod, inna pozycja importu) - nic nie zmienia i zapisuje powód.
 * SPDX-License-Identifier: GPL-3.0-or-later */
#include "ce.h"
IMPORT(CreateFileW); IMPORT(WriteFile); IMPORT(SetFilePointer); IMPORT(FlushFileBuffers); IMPORT(CloseHandle);
IMPORT(IsBadReadPtr); IMPORT(GetProcAddressW); IMPORT(LoadLibraryW); IMPORT(GetTickCount);
IMPORT(SystemTimeToFileTime); IMPORT(FileTimeToSystemTime); IMPORT(SetSystemTime); IMPORT(GetSystemTime);

typedef struct { u16 y, m, dow, d, h, mi, s, ms; } ST;

/* pierwsze 32 półsłowa funkcji navdrv ustawiającej czas (X210ECNI NK1 i obraz B karty, identyczne) */
static const u16 SIG[32] = {
    0x2f86, 0x4f22, 0x7fe0, 0x625c, 0x324c, 0x8421, 0x630c, 0xe040, 0x2039, 0x8840, 0x8b06, 0xe102,
    0x6033, 0x2019, 0x8802, 0x8b01, 0xa044, 0xe200, 0x6323, 0x7310, 0x6330, 0xe150, 0x633c, 0x3136,
    0x8903, 0xe163, 0x3316, 0x913e, 0x8b00, 0x913d, 0x331c, 0x6033 };
static const u32 ZNANE[] = { 0x03cf4988, 0x039e4988 };
#define CALL_OFF 0x8a                       /* mov.l @(disp,pc),r3 ; jsr @r3 -> pośrednik SetSystemTime */

static u32 g_log = 0xFFFFFFFF, g_orig, g_slot, g_pop, g_nlog;

static void lgs(const char *s)
{
    char b[120]; int n = 0; u32 w;
    while (s[n] && n < 118) { b[n] = s[n]; n++; }
    b[n++] = '\r'; b[n++] = '\n';
    if (g_log == 0xFFFFFFFF) {
        g_log = CE(CreateFileW, U(L"\\SystemSD\\wbczas.log"), 0x40000000, 1, 0, 4, 0x80, 0);
        if (g_log != 0xFFFFFFFF) CE(SetFilePointer, g_log, 0, 0, 2);
    }
    if (g_log != 0xFFFFFFFF) { CE(WriteFile, g_log, U(b), n, U(&w), 0); CE(FlushFileBuffers, g_log); }
}
static int put_hex(char *d, u32 v) { for (int i = 7; i >= 0; i--) { u32 x = (v >> (i * 4)) & 15; d[7 - i] = x < 10 ? '0' + x : 'a' + x - 10; } return 8; }
static int put_dec(char *d, u32 v, int w) { char t[12]; int n = 0; do { t[n++] = '0' + v % 10; v /= 10; } while (v || n < w); for (int i = 0; i < n; i++) d[i] = t[n - 1 - i]; return n; }
static void lg(const char *s, u32 v)
{
    char b[100]; int n = 0; while (s[n] && n < 80) { b[n] = s[n]; n++; }
    b[n++] = ' '; b[n++] = '0'; b[n++] = 'x'; n += put_hex(b + n, v); b[n] = 0; lgs(b);
}
static void lgt(const char *s, const ST *t)
{
    char b[100]; int n = 0; while (s[n] && n < 60) { b[n] = s[n]; n++; }
    b[n++] = ' '; n += put_dec(b + n, t->y, 4); b[n++] = '-'; n += put_dec(b + n, t->m, 2); b[n++] = '-';
    n += put_dec(b + n, t->d, 2); b[n++] = ' '; n += put_dec(b + n, t->h, 2); b[n++] = ':';
    n += put_dec(b + n, t->mi, 2); b[n++] = ':'; n += put_dec(b + n, t->s, 2); b[n++] = ' '; b[n++] = 'U';
    b[n++] = 'T'; b[n++] = 'C'; b[n] = 0; lgs(b);
}

/* SetSystemTime z navdrv trafia tutaj (ten sam proces, wywołanie przez tabelę importów) */
u32 wbc_settime(ST *st)
{
    ST t;
    for (int i = 0; i < 8; i++) ((volatile u16 *)&t)[i] = ((const u16 *)st)[i];   /* bez memcpy */
    int popr = 0;
    for (int k = 0; k < 3 && t.y >= 1980 && t.y < 2019; k++) {
        u32 ft[2];
        if (!CE(SystemTimeToFileTime, U(&t), U(ft))) break;
        u32 lo = ft[0] + 0x91000000u;                         /* + 0x001600a3_91000000 x 100 ns */
        u32 hi = ft[1] + 0x001600a3u + (lo < ft[0]);           /*   = dokładnie 1024 tygodnie   */
        ft[0] = lo; ft[1] = hi;
        if (!CE(FileTimeToSystemTime, U(ft), U(&t))) break;
        popr = 1;
    }
    if (popr) {
        g_pop++;
        if (g_nlog < 3 || (g_pop & 0x3ff) == 0) {          /* pierwsze poprawki i potem co 1024 */
            g_nlog++;
            lgt("GPS podal", st); lgt("  ustawiam", &t);
        }
    }
    return ce_call((void *)g_orig, 1, (const u32[]){ U(&t), 0, 0, 0 });
}

static int zgodna(u32 va)
{
    if (CE(IsBadReadPtr, va, 64)) return 0;
    const u16 *p = (const u16 *)va;
    for (int i = 0; i < 32; i++) if (p[i] != SIG[i]) return 0;
    return 1;
}
static u32 znajdz(void)
{
    for (u32 i = 0; i < sizeof(ZNANE) / 4; i++) if (zgodna(ZNANE[i])) return ZNANE[i];
    for (u32 pg = 0x02000000; pg < 0x04000000; pg += 0x1000) {   /* obszar modułów ROM (XIP) */
        if (CE(IsBadReadPtr, pg, 0x1000)) continue;
        const u16 *p = (const u16 *)pg;
        for (int i = 0; i < 0x800 - 32; i++)
            if (p[i] == SIG[0] && p[i + 1] == SIG[1] && p[i + 2] == SIG[2] && zgodna(pg + 2 * i)) return pg + 2 * i;
    }
    return 0;
}
static u32 pc_pool(u32 va)                  /* mov.l @(disp,pc),Rn -> adres słowa w puli */
{
    u16 op = *(const u16 *)va;
    return ((va & ~3u) + 4 + (op & 0xff) * 4);
}

static void instaluj(void)
{
    char b[100];
    lgs("=== wbczas start (zegar GPS +1024 tygodnie)");
    ST teraz; CE(GetSystemTime, U(&teraz)); lgt("zegar systemowy teraz", &teraz);
    u32 f = znajdz();
    if (!f) { lgs("nie znalazlem funkcji navdrv ustawiajacej czas - nic nie zmieniam"); return; }
    lg("funkcja navdrv", f);
    u32 c = f + CALL_OFF;
    if ((*(const u16 *)c & 0xff00) != 0xd300 || *(const u16 *)(c + 2) != 0x430b) {
        lg("inne wywolanie niz oczekiwane - nic nie zmieniam", *(const u16 *)c); return;
    }
    u32 thunk = *(const u32 *)pc_pool(c);
    if (CE(IsBadReadPtr, thunk, 12) || (*(const u16 *)thunk & 0xff00) != 0xd000 ||
        *(const u16 *)(thunk + 2) != 0x6002 || *(const u16 *)(thunk + 4) != 0x402b) {
        lg("inny posrednik importu - nic nie zmieniam", thunk); return;
    }
    u32 slot = *(const u32 *)pc_pool(thunk);
    u32 core = CE(LoadLibraryW, U(L"coredll.dll"));
    u32 sst = core ? CE(GetProcAddressW, core, U(L"SetSystemTime")) : 0;
    int n = 0; const char *t = "posrednik "; while (t[n]) { b[n] = t[n]; n++; }
    n += put_hex(b + n, thunk); t = ", pozycja importu "; for (int i = 0; t[i]; i++) b[n++] = t[i];
    n += put_hex(b + n, slot); b[n] = 0; lgs(b);
    if (CE(IsBadReadPtr, slot, 4)) { lgs("pozycja importu niedostepna w tym procesie - nic nie zmieniam"); return; }
    u32 cur = *(volatile u32 *)slot;
    lg("w pozycji jest", cur); lg("SetSystemTime z coredll", sst);
    if (cur == U(wbc_settime)) { lgs("juz zainstalowane"); return; }
    if (!sst || cur != sst) { lgs("pozycja nie wskazuje SetSystemTime - nic nie zmieniam"); return; }
    g_orig = sst; g_slot = slot;
    *(volatile u32 *)slot = U(wbc_settime);
    lgs(*(volatile u32 *)slot == U(wbc_settime) ? "zainstalowane: nastepna ramka daty z GPS ustawi zegar o 1024 tygodnie dalej"
                                                 : "zapis do pozycji importu nie wyszedl");
}

/* sterownik strumieniowy (RegisterDevice "WBC"): wystarczy Init; reszta to puste stuby */
u32 WBC_Init(u32 ctx) { instaluj(); return 0x57424331; }
u32 WBC_Deinit(u32 h) { return 1; }
u32 WBC_Open(u32 h, u32 acc, u32 sh) { return 0; }
u32 WBC_Close(u32 h) { return 1; }
u32 WBC_Read(u32 h, void *b, u32 n) { return 0; }
u32 WBC_Write(u32 h, const void *b, u32 n) { return 0; }
u32 WBC_Seek(u32 h, u32 a, u32 b) { return 0xFFFFFFFF; }
u32 WBC_IOControl(u32 h, u32 c) { return 0; }
void WBC_PowerUp(u32 h) {}
void WBC_PowerDown(u32 h) {}
int DllMain(void *hinst, u32 reason, void *reserved) { return 1; }
