/* kanal.c - otwiera ulubiony kanał CARWINGS o numerze z pliku o nazwie tej DLL (wb.txt/wb2.txt/wb3.txt,
 * numer jak na liście "Favourite Channels", domyślnie 3); log w wbN.log - tak jak dotknięcie
 * pozycji na liście: ForwardState(CWS_INFO_FAVORITE_CHANNEL_LIST_INI), potem
 * EventHandler(SK_SCT_FAVORITE_LIST_CLICK, indeks). Nawigacja łączy się z centrum (OCW) i pobiera kanał. */
#include "ss.h"
IMPORT(CreateThread); IMPORT(CloseHandle); IMPORT(FreeLibraryAndExitThread); IMPORT(CreateFileW);
IMPORT(ReadFile); IMPORT(WriteFile); IMPORT(SetFilePointer);
#include "selfcfg.h"
static WCHAR g_log[80];
static u32 ST_FAV_LIST_INI = 114;            /* CWS_INFO_FAVORITE_CHANNEL_LIST_INI (.181) */
static u32 SK_SCT_FAVORITE_LIST_CLICK = 0x09b2;  /* (.181); inna wersja: 2. i 3. liczba w wbN.txt */
static void *g_self;
static void logf(const char *s)
{
    WCHAR w[100]; int k = 0; for (; s[k] && k < 96; k++) w[k] = (unsigned char)s[k]; w[k++] = '\r'; w[k++] = '\n'; w[k] = 0;
    CE(OutputDebugStringW, U(w));
    u32 f = CE(CreateFileW, U(g_log), 0x40000000, 1, 0, 4, 0x80, 0);
    if (f != 0xFFFFFFFF) { u32 wr; CE(SetFilePointer, f, 0, 0, 2); int n = 0; while (s[n]) n++;
        CE(WriteFile, f, U(s), n, U(&wr), 0); CE(WriteFile, f, U("\r\n"), 2, U(&wr), 0); CE(CloseHandle, f); }
}
static u32 read_index(void)
{
    u32 p[3] = { 3, 114, 0x09b2 };
    self_params(g_self, p, 3);
    ST_FAV_LIST_INI = p[1]; SK_SCT_FAVORITE_LIST_CLICK = p[2];
    return (p[0] >= 1 && p[0] <= 99) ? p[0] : 3;
}
static u32 worker(void *arg)
{
    char m[64];
    if (!ss_open()) { logf("WB kanal: ScreenState not available"); goto out; }
    u32 fwd = CE(GetProcAddressW, ss_mod, U(L"?ForwardState@StateContext@ScreenState@HCXFC@@QAAXHW4LockParam@123@@Z"));
    u32 evp = CE(GetProcAddressW, ss_mod, U(L"?EventHandler@StateContext@ScreenState@HCXFC@@QAAXHH@Z"));
    if (!fwd || !evp) { logf("WB kanal: exports missing"); goto out; }
    u32 idx = read_index();
    m[0] = 0; { const char *p = "WB kanal: favourite #"; int n = 0; while (p[n]) { m[n] = p[n]; n++; }
        if (idx >= 10) m[n++] = '0' + idx / 10; m[n++] = '0' + idx % 10; m[n] = 0; }
    logf(m);
    { const u32 a[4] = { ss_ctx, ST_FAV_LIST_INI, 1, 0 }; ce_call((void *)fwd, 3, a); }
    CE(Sleep, 1500);
    { const u32 a[4] = { ss_ctx, SK_SCT_FAVORITE_LIST_CLICK, idx - 1, 0 }; ce_call((void *)evp, 3, a); }
    logf("WB kanal: click sent");
out:
    ss_close();
    CE(FreeLibraryAndExitThread, U(g_self), 0);
    return 0;
}
int DllMain(void *hinst, u32 reason, void *reserved)
{
    if (reason == 1) {
        g_self = hinst; self_path(hinst, L"log"); for (int i = 0; i < 80; i++) g_log[i] = g_selfpath[i];
        u32 h = CE(CreateThread, 0, 0, U(worker), 0, 0, 0); if (h) CE(CloseHandle, h); }
    return 1;
}
