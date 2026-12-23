/* ScreenState.dll (automat ekranów) z naszego DLL: zdarzenia jak kliknięcia w skórce */
#include "ce.h"
IMPORT(LoadLibraryW); IMPORT(GetProcAddressW); IMPORT(FreeLibrary); IMPORT(Sleep); IMPORT(OutputDebugStringW);
static u32 ss_mod, ss_ctx, ss_evh;
static int ss_open(void)
{
    ss_mod = CE(LoadLibraryW, U(L"ScreenState.dll"));
    if (!ss_mod) return 0;
    u32 g = CE(GetProcAddressW, ss_mod, U(L"?GetContext@State@ScreenState@HCXFC@@SAAAVStateContext@23@XZ"));
    ss_evh = CE(GetProcAddressW, ss_mod, U(L"?EventHandler@StateContext@ScreenState@HCXFC@@QAAXH@Z"));
    if (!g || !ss_evh) return 0;
    ss_ctx = ce_call((void *)g, 0, (const u32[4]){0});
    return ss_ctx != 0;
}
static void ss_event(u32 id) { const u32 a[4] = { ss_ctx, id, 0, 0 }; ce_call((void *)ss_evh, 2, a); }
static void ss_close(void) { if (ss_mod) CE(FreeLibrary, ss_mod); }
