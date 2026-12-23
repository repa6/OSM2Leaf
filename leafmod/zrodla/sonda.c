/* sonda.c (wb.dll pod przyciskiem ZE) - jednorazowa sonda tylko do odczytu, dopisuje do \SystemSD\WBSONDA.TXT:
 *  1. Bluetooth (BTA1:, BT_MGR): wersja stosu (IOCTL 6), nazwa radia (8), adres BT (14) - same "get",
 *     sterownik sprawdza długość bufora wyjściowego, nic nie wysyłamy do telefonu
 *  2. aktywne sterowniki (HKLM\Drivers\Active: Name + Key), wbudowane (Drivers\BuiltIn), klienci USB
 *  3. katalog główny systemu plików (gdzie montuje się slot A)
 *  4. czy istnieją urządzenia LCD1: (dotyk), SDC1:, DSK8: (slot A) i zdarzenie EVENT_LCD_TOUCH_KEY
 *     - otwierane bez praw dostępu i od razu zamykane, dotyku NIE czytamy (zabralibyśmy go nawigacji)
 * Każde naciśnięcie ZE = jeden przebieg; DLL się wyładowuje. */
#include "ce.h"
IMPORT(CreateThread); IMPORT(CloseHandle); IMPORT(FreeLibraryAndExitThread); IMPORT(Sleep);
IMPORT(CreateFileW); IMPORT(WriteFile); IMPORT(SetFilePointer); IMPORT(DeviceIoControl); IMPORT(GetLastError);
IMPORT(GetLocalTime); IMPORT(OutputDebugStringW); IMPORT(OpenEventW);
IMPORT(RegOpenKeyExW); IMPORT(RegEnumKeyExW); IMPORT(RegQueryValueExW); IMPORT(RegCloseKey);
IMPORT(FindFirstFileW); IMPORT(FindNextFileW); IMPORT(FindClose);

#define HKLM 0x80000002u
static void *g_self;
static char lb[12288]; static int ll;

static int whex(char *d, u32 v, int n) { const char *h = "0123456789abcdef"; for (int i = 0; i < n; i++) d[i] = h[(v >> (4 * (n - 1 - i))) & 15]; return n; }
static int wdec(char *d, u32 v) { char t[12]; int n = 0; do { t[n++] = '0' + v % 10; v /= 10; } while (v); for (int i = 0; i < n; i++) d[i] = t[n - 1 - i]; return n; }
static int scpy(char *d, const char *s) { int n = 0; while (s[n]) { d[n] = s[n]; n++; } return n; }
static int wcpy(char *d, const WCHAR *s, int max) { int n = 0; while (n < max && s[n]) { d[n] = s[n] < 128 ? (char)s[n] : '?'; n++; } return n; }
static void flush(void)
{
    if (!ll) return;
    u32 f = CE(CreateFileW, U(L"\\SystemSD\\WBSONDA.TXT"), 0x40000000, 1, 0, 4, 0x80, 0);
    if (f != 0xFFFFFFFF) { u32 wr; CE(SetFilePointer, f, 0, 0, 2); CE(WriteFile, f, U(lb), ll, U(&wr), 0); CE(CloseHandle, f); }
    ll = 0;
}
static void line(const char *s, int n)
{
    if (ll + n + 2 > (int)sizeof(lb)) flush();
    for (int i = 0; i < n; i++) lb[ll++] = s[i];
    lb[ll++] = '\r'; lb[ll++] = '\n';
}

/* ---------- Bluetooth ---------- */
static void bt_get(u32 h, int idx, const char *name, u32 outlen)
{
    unsigned char out[260]; u32 got = 0; char b[160]; int n;
    for (int i = 0; i < 260; i++) out[i] = 0;
    u32 r = CE(DeviceIoControl, h, 0x80192000u + 4 * idx, 0, 0, U(out), outlen, U(&got), 0);
    u32 e = r ? 0 : CE0(GetLastError);
    n = scpy(b, "bt "); n += scpy(b + n, name); n += scpy(b + n, " r="); n += wdec(b + n, r);
    n += scpy(b + n, " err="); n += wdec(b + n, e); n += scpy(b + n, " got="); n += wdec(b + n, got);
    line(b, n);
    u32 m = got && got <= outlen ? got : 32;
    for (u32 o = 0; o < m; o += 32) {
        n = scpy(b, "   ");
        for (u32 i = o; i < o + 32 && i < m; i++) n += whex(b + n, out[i], 2);
        b[n++] = ' ';
        for (u32 i = o; i < o + 32 && i < m; i++) b[n++] = (out[i] >= 32 && out[i] < 127) ? out[i] : '.';
        line(b, n);
    }
}
static void probe_bt(void)
{
    char b[80]; int n;
    u32 h = CE(CreateFileW, U(L"BTA1:"), 0xC0000000u, 3, 0, 3, 0, 0);
    if (h == 0xFFFFFFFF) { n = scpy(b, "bt BTA1: open FAILED err="); n += wdec(b + n, CE0(GetLastError)); line(b, n); return; }
    line("bt BTA1: open ok", 16);
    bt_get(h, 6, "stackGetVersion", 256);
    bt_get(h, 8, "GetLocalDeviceName", 256);
    bt_get(h, 14, "GetRegBdAddr", 16);
    CE(CloseHandle, h);
}

/* ---------- rejestr ---------- */
static int reg_str(u32 key, const WCHAR *val, char *d, int max)
{
    WCHAR w[130]; u32 type = 0, sz = sizeof(w) - 2;
    if (CE(RegQueryValueExW, key, U(val), 0, U(&type), U(w), U(&sz))) return 0;
    w[sz / 2 < 129 ? sz / 2 : 129] = 0;
    if (type == 4) { u32 v = *(u32 *)w; int n = scpy(d, "0x"); return n + whex(d + n, v, 8); }
    return wcpy(d, w, max);
}
static void reg_list(const WCHAR *path, const char *title, int vals, int depth)
{
    char b[200]; int n; u32 k = 0;
    n = scpy(b, "== "); n += scpy(b + n, title); line(b, n);
    if (CE(RegOpenKeyExW, HKLM, U(path), 0, 0, U(&k))) { line("   (brak klucza)", 16); return; }
    for (u32 i = 0; i < 200; i++) {
        WCHAR sub[64]; u32 sl = 64;
        if (CE(RegEnumKeyExW, k, i, U(sub), U(&sl), 0, 0, 0, 0)) break;
        n = scpy(b, "   "); n += wcpy(b + n, sub, 60);
        u32 s = 0;
        if (!CE(RegOpenKeyExW, k, U(sub), 0, 0, U(&s))) {
            if (vals) {
                n += scpy(b + n, "  Name="); n += reg_str(s, L"Name", b + n, 20);
                n += scpy(b + n, "  Key="); n += reg_str(s, L"Key", b + n, 90);
            } else if (depth > 1) {
                n += scpy(b + n, " :");
                for (u32 j = 0; j < 12 && n < 180; j++) {
                    WCHAR s2[40]; u32 l2 = 40;
                    if (CE(RegEnumKeyExW, s, j, U(s2), U(&l2), 0, 0, 0, 0)) break;
                    b[n++] = ' '; n += wcpy(b + n, s2, 30);
                }
            } else {
                n += scpy(b + n, "  Dll="); n += reg_str(s, L"Dll", b + n, 30);
                n += scpy(b + n, " Prefix="); n += reg_str(s, L"Prefix", b + n, 6);
            }
            CE(RegCloseKey, s);
        }
        line(b, n > 198 ? 198 : n);
    }
    CE(RegCloseKey, k);
}

/* ---------- pliki i urządzenia ---------- */
static void probe_root(void)
{
    u32 fd[150]; char b[120]; int n;
    line("== katalog glowny (attr 0x100 = punkt montowania)", 49);
    u32 h = CE(FindFirstFileW, U(L"\\*"), U(fd));
    if (h == 0xFFFFFFFF) { line("   FindFirstFile FAILED", 23); return; }
    do {
        n = scpy(b, "   "); n += whex(b + n, fd[0], 4); b[n++] = ' ';
        n += wcpy(b + n, (const WCHAR *)((char *)fd + 40), 80); line(b, n);
    } while (CE(FindNextFileW, h, U(fd)));
    CE(FindClose, h);
}
static void dev_exists(const WCHAR *name, const char *cname)
{
    char b[80]; int n = scpy(b, "   "); n += scpy(b + n, cname);
    u32 h = CE(CreateFileW, U(name), 0, 3, 0, 3, 0, 0);      /* bez praw: tylko sprawdzenie, czy jest */
    if (h == 0xFFFFFFFF) { n += scpy(b + n, " brak/odmowa err="); n += wdec(b + n, CE0(GetLastError)); }
    else { n += scpy(b + n, " jest"); CE(CloseHandle, h); }
    line(b, n);
}

static u32 worker(void *arg)
{
    char b[80]; int n;
    u16 st[8]; CE(GetLocalTime, U(st));
    n = scpy(b, "=== WB sonda "); n += wdec(b + n, st[0]); b[n++] = '-'; n += wdec(b + n, st[1]); b[n++] = '-';
    n += wdec(b + n, st[3]); b[n++] = ' '; n += wdec(b + n, st[4]); b[n++] = ':'; n += wdec(b + n, st[5]); line(b, n);
    flush();
    probe_bt(); flush();
    line("== urzadzenia", 13);
    dev_exists(L"LCD1:", "LCD1:"); dev_exists(L"TPL1:", "TPL1:"); dev_exists(L"SDC1:", "SDC1:");
    dev_exists(L"DSK8:", "DSK8:"); dev_exists(L"DSK9:", "DSK9:"); dev_exists(L"COM8:", "COM8:");
    {
        u32 e = CE(OpenEventW, 0x1F0003, 0, U(L"EVENT_LCD_TOUCH_KEY"));
        n = scpy(b, "   EVENT_LCD_TOUCH_KEY "); n += scpy(b + n, e ? "jest" : "brak"); line(b, n);
        if (e) CE(CloseHandle, e);
    }
    flush();
    probe_root(); flush();
    reg_list(L"Drivers\\Active", "Drivers\\Active", 1, 1); flush();
    reg_list(L"Drivers\\BuiltIn", "Drivers\\BuiltIn", 0, 1); flush();
    reg_list(L"Drivers\\USB\\ClientDrivers", "Drivers\\USB\\ClientDrivers", 0, 2); flush();
    line("=== koniec", 10); flush();
    CE(FreeLibraryAndExitThread, U(g_self), 0);
    return 0;
}
int DllMain(void *hinst, u32 reason, void *reserved)
{
    if (reason == 1) { g_self = hinst; u32 h = CE(CreateThread, 0, 0, U(worker), 0, 0, 0); if (h) CE(CloseHandle, h); }
    return 1;
}
