/* poisonda.c - sonda dla rozwoju (nie dla kreatora): zdarzenia interfejsu i obiekty punktu (OBJDLL)
 * w czasie przeglądania POI. Ładowana przyciskiem, zostaje w pamięci; log \SystemSD\WBPOI.LOG:
 *   - każde zdarzenie EventHandler (id, czas),
 *   - po zdarzeniu (i co 2 s) OBJ_PntInfo: link (121 B), dom (48 B @0x988), napis (0x620 B @0x9b8)
 *     oraz OBJ_PrePnt: link (48 B) - zrzut, gdy się zmienił.
 * SPDX-License-Identifier: GPL-3.0-or-later */
#include "ce.h"
IMPORT(CreateThread); IMPORT(CloseHandle); IMPORT(Sleep); IMPORT(SetKMode); IMPORT(GetTickCount);
IMPORT(CreateFileW); IMPORT(WriteFile); IMPORT(SetFilePointer); IMPORT(LoadLibraryW); IMPORT(GetProcAddressW);
IMPORT(VirtualProtect); IMPORT(CreateEventW); IMPORT(EventModify); IMPORT(WaitForSingleObject); IMPORT(ReadFile);
#include "selfcfg.h"

static void *g_hinst;
static volatile u32 *IAT_EVENTHANDLER = (volatile u32 *)0x01cd81e4;
static u32 orig_evh, g_ev;
#define NEV 256
static volatile u32 g_evid[NEV], g_evt[NEV], g_evw;
static u32 fn_pid, fn_plink, fn_phouse, fn_pstr, fn_qid, fn_qlink;

static int whex(char *d, u32 v, int n) { const char *h = "0123456789abcdef"; for (int i = 0; i < n; i++) d[i] = h[(v >> (4 * (n - 1 - i))) & 15]; return n; }
static int wdec(char *d, u32 v) { char t[12]; int n = 0; do { t[n++] = '0' + v % 10; v /= 10; } while (v); for (int i = 0; i < n; i++) d[i] = t[n - 1 - i]; return n; }
static int scpy(char *d, const char *s) { int n = 0; while (s[n]) { d[n] = s[n]; n++; } return n; }
static char lb[16384]; static int ll;
static void flush(void)
{
    if (!ll) return;
    u32 f = CE(CreateFileW, U(L"\\SystemSD\\WBPOI.LOG"), 0x40000000, 1, 0, 4, 0x80, 0);
    if (f != 0xFFFFFFFF) { u32 wr; CE(SetFilePointer, f, 0, 0, 2); CE(WriteFile, f, U(lb), ll, U(&wr), 0); CE(CloseHandle, f); }
    ll = 0;
}
static void line(const char *s, int n)
{
    if (ll + n + 16 > (int)sizeof(lb)) flush();
    ll += wdec(lb + ll, CE0(GetTickCount)); lb[ll++] = ' ';
    for (int i = 0; i < n; i++) lb[ll++] = s[i];
    lb[ll++] = '\r'; lb[ll++] = '\n';
}
static void zrzut(const char *co, const unsigned char *p, int len)
{
    char b[200]; int n;
    int dl = len; while (dl > 0 && !p[dl - 1]) dl--;        /* końcowe zera pomijamy */
    n = scpy(b, co); n += scpy(b + n, " len="); n += wdec(b + n, len); n += scpy(b + n, " niezerowe="); n += wdec(b + n, dl); line(b, n);
    for (int o = 0; o < dl; o += 32) {
        n = scpy(b, "  +"); n += whex(b + n, o, 3); b[n++] = ' ';
        int k = dl - o < 32 ? dl - o : 32;
        for (int i = 0; i < k; i++) n += whex(b + n, p[o + i], 2);
        for (int i = k; i < 32; i++) { b[n++] = ' '; b[n++] = ' '; }
        b[n++] = ' ';
        for (int i = 0; i < k; i++) b[n++] = (p[o + i] >= 32 && p[o + i] < 127) ? p[o + i] : '.';
        line(b, n);
    }
}
static int rozne(const unsigned char *a, const unsigned char *b, int n) { for (int i = 0; i < n; i++) if (a[i] != b[i]) return 1; return 0; }
static void kopiuj(unsigned char *d, const unsigned char *s, int n) { for (int i = 0; i < n; i++) d[i] = s[i]; }

static int g_ok_start;
static unsigned char s_link[128], s_house[48], s_str[0x620], s_pre[48];
static unsigned char o_link[128], o_house[48], o_str[0x620], o_pre[48];
static void obiekty(const char *powod)
{
    u32 id = 0, r;
    if (!g_ok_start) { line("obiekty: PntInfo_getObjID", 25); flush(); }
    if (fn_pid) {
        u32 a[2] = { U(&id), 0 };
        r = ce_call((void *)fn_pid, 1, a);
        if (!g_ok_start) { char t[40]; int k = scpy(t, "  r="); k += whex(t + k, r, 8); k += scpy(t + k, " id="); k += whex(t + k, id, 8); line(t, k); flush(); }
        if (!r || id) {
            { u32 b[2] = { id, U(s_link) }; ce_call((void *)fn_plink, 2, b); }
            { u32 b[2] = { id, U(s_house) }; ce_call((void *)fn_phouse, 2, b); }
            { u32 b[2] = { id, U(s_str) }; ce_call((void *)fn_pstr, 2, b); }
        }
    }
    if (!g_ok_start) { line("obiekty: PrePnt", 15); flush(); }
    if (fn_qid) {
        u32 q = 0; u32 a[2] = { U(&q), 0 };
        if (!ce_call((void *)fn_qid, 2, a)) { u32 b[2] = { q, U(s_pre) }; ce_call((void *)fn_qlink, 2, b); }
    }
    char b[80]; int n;
    int z1 = rozne(s_link, o_link, 121), z2 = rozne(s_house, o_house, 48), z3 = rozne(s_str, o_str, 0x620), z4 = rozne(s_pre, o_pre, 48);
    if (!(z1 | z2 | z3 | z4)) return;
    n = scpy(b, "--- zmiana obiektow po "); n += scpy(b + n, powod); line(b, n);
    if (z1) { zrzut("PntInfo.link", s_link, 121); kopiuj(o_link, s_link, 121); }
    if (z2) { zrzut("PntInfo.dom", s_house, 48); kopiuj(o_house, s_house, 48); }
    if (z3) { zrzut("PntInfo.napis", s_str, 0x620); kopiuj(o_str, s_str, 0x620); }
    if (z4) { zrzut("PrePnt.link", s_pre, 48); kopiuj(o_pre, s_pre, 48); }
}

static void hook_evh(u32 ctx, u32 id)
{
    u32 w = g_evw; g_evid[w % NEV] = id; g_evt[w % NEV] = CE0(GetTickCount); g_evw = w + 1;
    if (g_ev) CE(EventModify, g_ev, 3);
    const u32 a[4] = { ctx, id, 0, 0 };
    ce_call((void *)orig_evh, 2, a);
}
static u32 worker(void *arg)
{
    char b[96]; int n;
    CE(SetKMode, 1);
    { u32 p[1] = { 0x01cd81e4 }; self_params(g_hinst, p, 1); IAT_EVENTHANDLER = (volatile u32 *)p[0]; }
    line("=== WB poisonda", 15);
    u32 o = CE(LoadLibraryW, U(L"OBJDLL.dll"));
    if (o) {
        fn_pid = CE(GetProcAddressW, o, U(L"OBJ_PntInfo_getObjID"));
        fn_plink = CE(GetProcAddressW, o, U(L"OBJ_PntInfo_readNeighborLink"));
        fn_phouse = CE(GetProcAddressW, o, U(L"OBJ_PntInfo_readHouseNoPnt"));
        fn_pstr = CE(GetProcAddressW, o, U(L"OBJ_PntInfo_readPntString"));
        fn_qid = CE(GetProcAddressW, o, U(L"OBJ_PrePnt_getObjID"));
        fn_qlink = CE(GetProcAddressW, o, U(L"OBJ_PrePnt_readNeighborLink"));
    }
    n = scpy(b, "OBJDLL "); n += whex(b + n, o, 8); n += scpy(b + n, fn_pid && fn_pstr && fn_qid ? " funkcje ok" : " BRAK funkcji"); line(b, n);
    g_ev = CE(CreateEventW, 0, 0, 0, 0);
    {
        u32 ss = CE(LoadLibraryW, U(L"ScreenState.dll"));
        u32 evh = ss ? CE(GetProcAddressW, ss, U(L"?EventHandler@StateContext@ScreenState@HCXFC@@QAAXH@Z")) : 0;
        u32 old = 0; CE(VirtualProtect, U(IAT_EVENTHANDLER), 4, 0x04, U(&old));
        orig_evh = *IAT_EVENTHANDLER;
        if (evh && orig_evh) { *IAT_EVENTHANDLER = U(hook_evh); line("hook ok", 7); } else line("hook FAILED", 11);
    }
    flush();
    obiekty("start");
    g_ok_start = 1;
    line("start ok", 8);
    flush();
    u32 r = 0;
    for (;;) {
        CE(WaitForSingleObject, g_ev, 2000);
        CE(Sleep, 300);                          /* niech ekran zdąży zapisać obiekty */
        u32 w = g_evw;
        while (r != w) {
            n = scpy(b, "ev 0x"); n += whex(b + n, g_evid[r % NEV], 4); n += scpy(b + n, " t="); n += wdec(b + n, g_evt[r % NEV]);
            line(b, n); r++;
        }
        obiekty("zdarzeniu");
        flush();
    }
    return 0;
}
int DllMain(void *hinst, u32 reason, void *reserved)
{
    if (reason == 1) { g_hinst = hinst; u32 h = CE(CreateThread, 0, 0, U(worker), 0, 0, 0); if (h) CE(CloseHandle, h); }
    return 1;
}
