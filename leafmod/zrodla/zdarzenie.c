/* zdarzenie.c - wysyła do automatu ekranów (ScreenState) listę zdarzeń z pliku o nazwie DLL (.txt),
 * np. "0x872,0xbaf" (domyślnie): MAP (wraca na mapę), potem SK_SCT_SELF_DIAGNOSTIC_MENU_CLICK = menu serwisowe
 * (to samo zdarzenie, które nawigacja wysyła po sekwencji MAP×3, POWER×2, MAP). Przerwa między zdarzeniami 1 s. */
#include "ss.h"
IMPORT(CreateThread); IMPORT(FreeLibraryAndExitThread); IMPORT(CloseHandle);
IMPORT(CreateFileW); IMPORT(ReadFile);
#include "selfcfg.h"
static void *g_self;
static u32 lista[8]; static int nlista;

static void czytaj_liste(void)
{
    self_path(g_self, L"txt");
    char b[96]; u32 rd = 0;
    u32 f = CE(CreateFileW, U(g_selfpath), 0x80000000, 1, 0, 3, 0x80, 0);
    if (f != 0xFFFFFFFF) { CE(ReadFile, f, U(b), 95, U(&rd), 0); CE(CloseHandle, f); }
    u32 i = 0;
    while (i < rd && nlista < 8) {
        while (i < rd && (b[i] == ' ' || b[i] == ',' || b[i] == ';' || b[i] == '\t')) i++;
        if (i >= rd || b[i] == '\r' || b[i] == '\n') break;
        u32 v = 0, any = 0;
        if (i + 1 < rd && b[i] == '0' && (b[i + 1] == 'x' || b[i + 1] == 'X')) {
            for (i += 2; i < rd; i++) { char c = b[i]; u32 d = c >= '0' && c <= '9' ? c - '0' : c >= 'a' && c <= 'f' ? c - 'a' + 10 : c >= 'A' && c <= 'F' ? c - 'A' + 10 : 99; if (d > 15) break; v = v * 16 + d; any = 1; }
        } else for (; i < rd && b[i] >= '0' && b[i] <= '9'; i++) { v = v * 10 + b[i] - '0'; any = 1; }
        if (!any) break;
        lista[nlista++] = v;
    }
    if (!nlista) { lista[0] = 0x872; lista[1] = 0xbaf; nlista = 2; }
}
static u32 worker(void *arg)
{
    czytaj_liste();
    CE(Sleep, 300);
    if (ss_open()) {
        for (int i = 0; i < nlista; i++) { if (i) CE(Sleep, 1000); ss_event(lista[i]); }
    }
    ss_close();
    CE(FreeLibraryAndExitThread, U(g_self), 0);
    return 0;
}
int DllMain(void *hinst, u32 reason, void *reserved)
{
    if (reason == 1) { g_self = hinst; u32 h = CE(CreateThread, 0, 0, U(worker), 0, 0, 0); if (h) CE(CloseHandle, h); }
    return 1;
}
