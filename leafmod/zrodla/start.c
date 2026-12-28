/* start.c (wb_start.dll, na karcie jako wba.dll) - jeden program startowy z karty.
 *
 * Autostart leafmod (leaf_hook --site auto) ładuje przy pierwszym zdarzeniu interfejsu po
 * uruchomieniu radia jeden plik: \SystemSD\wba.dll. To jest on. W osobnym wątku:
 *   - \SystemSD\wbczas.dll jest na karcie -> RegisterDevice("WBC"): menedżer urządzeń ładuje
 *     sterownik zegara do swojego procesu (tego z navdrv.dll), zobacz czas.c;
 *   - \SystemSD\wbalert.dll jest na karcie -> LoadLibrary: alerty z Home Assistanta (alerty.c);
 *   - \SystemSD\wblad.dll jest na karcie -> LoadLibrary: ekran ładowarek (ladowarki.c) w miejscu
 *     fabrycznego wyszukiwania ładowarek w menu (parametry w wblad.txt);
 *   - \SystemSD\wbbat.dll jest na karcie -> LoadLibrary: ekran baterii (leafspy.c) widoczny od razu
 *     po uruchomieniu zamiast mapy (parametry w wbbat.txt);
 *   - \SystemSD\wblogi.dll jest na karcie -> LoadLibrary: ekran "Wyślij logi do HA" (logi.c) w miejscu
 *     Informacje o ruchu > Pogoda (parametry w wblogi.txt).
 * Log: \SystemSD\wbstart.log.
 * SPDX-License-Identifier: GPL-3.0-or-later */
#include "ce.h"
IMPORT(CreateThread); IMPORT(FreeLibraryAndExitThread); IMPORT(CloseHandle); IMPORT(Sleep);
IMPORT(CreateFileW); IMPORT(WriteFile); IMPORT(SetFilePointer); IMPORT(FlushFileBuffers);
IMPORT(GetFileAttributesW); IMPORT(RegisterDevice); IMPORT(LoadLibraryW); IMPORT(GetLastError);

static void *g_self; static u32 g_log = 0xFFFFFFFF;
static void lg(const char *s, u32 v)
{
    char b[96]; int n = 0; while (s[n] && n < 60) { b[n] = s[n]; n++; }
    b[n++] = ' '; b[n++] = '0'; b[n++] = 'x';
    for (int i = 7; i >= 0; i--) { u32 d = (v >> (i * 4)) & 15; b[n++] = d < 10 ? '0' + d : 'a' + d - 10; }
    b[n++] = '\r'; b[n++] = '\n'; u32 w;
    if (g_log != 0xFFFFFFFF) { CE(WriteFile, g_log, U(b), n, U(&w), 0); CE(FlushFileBuffers, g_log); }
}
static int jest(const WCHAR *p) { return CE(GetFileAttributesW, U(p)) != 0xFFFFFFFF; }
static u32 worker(void *arg)
{
    g_log = CE(CreateFileW, U(L"\\SystemSD\\wbstart.log"), 0x40000000, 1, 0, 4, 0x80, 0);
    if (g_log != 0xFFFFFFFF) CE(SetFilePointer, g_log, 0, 0, 2);
    lg("=== wb_start", 0);
    if (jest(L"\\SystemSD\\wbczas.dll")) {
        u32 h = CE(RegisterDevice, U(L"WBC"), 1, U(L"\\SystemSD\\wbczas.dll"), 0);
        lg(h ? "zegar: sterownik WBC1 zarejestrowany" : "zegar: RegisterDevice blad", h ? h : CE0(GetLastError));
    }
    if (jest(L"\\SystemSD\\wbalert.dll")) {
        u32 m = CE(LoadLibraryW, U(L"\\SystemSD\\wbalert.dll"));
        lg(m ? "alerty: zaladowane" : "alerty: LoadLibrary blad", m ? m : CE0(GetLastError));
    }
    if (jest(L"\\SystemSD\\wblad.dll")) {
        u32 m = CE(LoadLibraryW, U(L"\\SystemSD\\wblad.dll"));
        lg(m ? "ladowarki: zaladowane" : "ladowarki: LoadLibrary blad", m ? m : CE0(GetLastError));
    }
    if (jest(L"\\SystemSD\\wbbat.dll")) {
        u32 m = CE(LoadLibraryW, U(L"\\SystemSD\\wbbat.dll"));
        lg(m ? "bateria: zaladowane" : "bateria: LoadLibrary blad", m ? m : CE0(GetLastError));
    }
    if (jest(L"\\SystemSD\\wblogi.dll")) {
        u32 m = CE(LoadLibraryW, U(L"\\SystemSD\\wblogi.dll"));
        lg(m ? "logi: zaladowane" : "logi: LoadLibrary blad", m ? m : CE0(GetLastError));
    }
    if (g_log != 0xFFFFFFFF) CE(CloseHandle, g_log);
    CE(FreeLibraryAndExitThread, U(g_self), 0);
    return 0;
}
int DllMain(void *hinst, u32 reason, void *reserved)
{
    if (reason == 1) { g_self = hinst; u32 t = CE(CreateThread, 0, 0, U(worker), 0, 0, 0); if (t) CE(CloseHandle, t); }
    return 1;
}
