/* asystent.c - asystent głosowy telefonu (Siri / Google) pod przyciskiem.
 * BT_MGR IOCTL 0x801920e4 (n=57, bt_hfp_rap_sendCustomCmd): wejście 1 bajt = numer gotowej komendy AT.
 * Numer 1 to fabrycznie "AT+CIND=?"; łatka bt_bvra.py zmienia go w BT_MGR na karcie na "AT+BVRA=1"
 * (start asystenta w telefonie). Bez łatki naciśnięcie wysyła tylko nieszkodliwe AT+CIND=?.
 * UWAGA: IOCTL 37 (0x80192094) to bt_hfp_rap_dial (wybieranie numeru) - nie używać.
 * Log: plik o nazwie DLL z rozszerzeniem .log, czas lokalny + tick + wynik. */
#include "ce.h"
IMPORT(CreateThread); IMPORT(CloseHandle); IMPORT(FreeLibraryAndExitThread); IMPORT(Sleep);
IMPORT(CreateFileW); IMPORT(WriteFile); IMPORT(ReadFile); IMPORT(SetFilePointer); IMPORT(DeviceIoControl);
IMPORT(GetLastError); IMPORT(GetLocalTime); IMPORT(GetTickCount);
#include "selfcfg.h"

#define IOCTL_HFP_CUSTOM 0x801920e4u
static void *g_self;
static char lb[1024]; static int ll;

static int wdec(char *d, u32 v) { char t[12]; int n = 0; do { t[n++] = '0' + v % 10; v /= 10; } while (v); for (int i = 0; i < n; i++) d[i] = t[n - 1 - i]; return n; }
static int whex(char *d, u32 v, int n) { const char *h = "0123456789abcdef"; for (int i = 0; i < n; i++) d[i] = h[(v >> (4 * (n - 1 - i))) & 15]; return n; }
static int scpy(char *d, const char *s) { int n = 0; while (s[n]) { d[n] = s[n]; n++; } return n; }
static void line(const char *s, int n) { for (int i = 0; i < n && ll < (int)sizeof(lb) - 2; i++) lb[ll++] = s[i]; lb[ll++] = '\r'; lb[ll++] = '\n'; }
static void flush(void)
{
    self_path(g_self, L"log");
    u32 f = CE(CreateFileW, U(g_selfpath), 0x40000000, 1, 0, 4, 0x80, 0);
    if (f != 0xFFFFFFFF) { u32 wr; CE(SetFilePointer, f, 0, 0, 2); CE(WriteFile, f, U(lb), ll, U(&wr), 0); CE(CloseHandle, f); }
    ll = 0;
}
static int wyslij(u32 h, unsigned char numer, const char *cmd)
{
    char b[120]; int n;
    u32 out = 0xFFFFFFFF, got = 0, t0 = CE0(GetTickCount);
    u32 r = CE(DeviceIoControl, h, IOCTL_HFP_CUSTOM, U(&numer), 1, U(&out), 4, U(&got), 0);
    u32 e = r ? 0 : CE0(GetLastError), dt = CE0(GetTickCount) - t0;
    n = scpy(b, "  "); n += scpy(b + n, cmd); n += scpy(b + n, " r="); n += wdec(b + n, r);
    n += scpy(b + n, " err="); n += wdec(b + n, e); n += scpy(b + n, " status=0x"); n += whex(b + n, out, 8);
    n += scpy(b + n, " got="); n += wdec(b + n, got); n += scpy(b + n, " ms="); n += wdec(b + n, dt);
    line(b, n);
    return r != 0;
}
static u32 worker(void *arg)
{
    char b[80]; int n; u16 st[8]; CE(GetLocalTime, U(st));
    u32 now = CE0(GetTickCount);
    n = scpy(b, "=== WB asystent "); n += wdec(b + n, st[0]); b[n++] = '-'; n += wdec(b + n, st[1]); b[n++] = '-';
    n += wdec(b + n, st[3]); b[n++] = ' '; n += wdec(b + n, st[4]); b[n++] = ':'; n += wdec(b + n, st[5]); b[n++] = ':';
    n += wdec(b + n, st[6]); n += scpy(b + n, " tick="); n += wdec(b + n, now); line(b, n);
    u32 h = CE(CreateFileW, U(L"BTA1:"), 0xC0000000u, 3, 0, 3, 0, 0);
    if (h == 0xFFFFFFFF) {
        n = scpy(b, "  BTA1: open FAILED err="); n += wdec(b + n, CE0(GetLastError)); line(b, n);
    } else {
        wyslij(h, 1, "custom#1 (AT+BVRA=1 z latki, inaczej AT+CIND=?)");
        CE(CloseHandle, h);
    }
    flush();
    CE(FreeLibraryAndExitThread, U(g_self), 0);
    return 0;
}
int DllMain(void *hinst, u32 reason, void *reserved)
{
    if (reason == 1) { g_self = hinst; u32 h = CE(CreateThread, 0, 0, U(worker), 0, 0, 0); if (h) CE(CloseHandle, h); }
    return 1;
}
