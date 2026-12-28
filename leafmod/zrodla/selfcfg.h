/* selfcfg.h - parametr DLL z pliku o tej samej nazwie co DLL: \SystemSD\wb2.dll -> \SystemSD\wb2.txt
 * (leafmod zapisuje WB.TXT, WB2.TXT, WB3.TXT). Liczba dziesiętna albo 0x... szesnastkowa. */
IMPORT(GetModuleFileNameW);
static WCHAR g_selfpath[80];
static void self_path(void *hinst, const WCHAR *ext)       /* ext: L"txt" / L"log" */
{
    u32 n = CE(GetModuleFileNameW, U(hinst), U(g_selfpath), 76);
    if (!n || n > 76) { const WCHAR *d = L"\\SystemSD\\wb.txt"; int i = 0; while (d[i]) { g_selfpath[i] = d[i]; i++; } g_selfpath[i] = 0; return; }
    int dot = -1; for (u32 i = 0; i < n; i++) if (g_selfpath[i] == '.') dot = i;
    if (dot < 0) dot = n;
    g_selfpath[dot] = '.'; for (int i = 0; i < 3; i++) g_selfpath[dot + 1 + i] = ext[i]; g_selfpath[dot + 4] = 0;
}
static u32 self_param(void *hinst, u32 def)
{
    self_path(hinst, L"txt");
    u32 f = CE(CreateFileW, U(g_selfpath), 0x80000000, 1, 0, 3, 0x80, 0);
    if (f == 0xFFFFFFFF) return def;
    char b[24]; u32 rd = 0; CE(ReadFile, f, U(b), 23, U(&rd), 0); CE(CloseHandle, f);
    u32 i = 0, v = 0, any = 0;
    while (i < rd && (b[i] == ' ' || b[i] == '\t')) i++;
    if (i + 1 < rd && b[i] == '0' && (b[i + 1] == 'x' || b[i + 1] == 'X')) {
        for (i += 2; i < rd; i++) {
            char c = b[i]; u32 d = c >= '0' && c <= '9' ? c - '0' : c >= 'a' && c <= 'f' ? c - 'a' + 10 : c >= 'A' && c <= 'F' ? c - 'A' + 10 : 99;
            if (d > 15) break; v = v * 16 + d; any = 1;
        }
    } else for (; i < rd && b[i] >= '0' && b[i] <= '9'; i++) { v = v * 10 + b[i] - '0'; any = 1; }
    return any ? v : def;
}

/* Lista liczb z tego samego pliku: "a,b,c" (dziesiętnie albo 0x...). Zwraca ile odczytano;
 * brakujące pozycje zostają z wartościami domyślnymi w out[]. leafmod dopisuje tak adresy
 * i numery zdarzeń wyszukane na karcie (adresy.py), gdy wersja oprogramowania jest inna niż .181. */
static int self_params(void *hinst, u32 *out, int n)
{
    self_path(hinst, L"txt");
    u32 f = CE(CreateFileW, U(g_selfpath), 0x80000000, 1, 0, 3, 0x80, 0);
    if (f == 0xFFFFFFFF) return 0;
    char b[160]; u32 rd = 0; CE(ReadFile, f, U(b), 159, U(&rd), 0); CE(CloseHandle, f);
    u32 i = 0; int k = 0;
    while (i < rd && k < n) {
        while (i < rd && (b[i] == ' ' || b[i] == ',' || b[i] == ';' || b[i] == '\t')) i++;
        if (i >= rd || b[i] == '\r' || b[i] == '\n') break;
        u32 v = 0, any = 0;
        if (i + 1 < rd && b[i] == '0' && (b[i + 1] == 'x' || b[i + 1] == 'X')) {
            for (i += 2; i < rd; i++) { char c = b[i]; u32 d = c >= '0' && c <= '9' ? c - '0' : c >= 'a' && c <= 'f' ? c - 'a' + 10 : c >= 'A' && c <= 'F' ? c - 'A' + 10 : 99; if (d > 15) break; v = v * 16 + d; any = 1; }
        } else for (; i < rd && b[i] >= '0' && b[i] <= '9'; i++) { v = v * 10 + b[i] - '0'; any = 1; }
        if (!any) break;
        out[k++] = v;
    }
    return k;
}
