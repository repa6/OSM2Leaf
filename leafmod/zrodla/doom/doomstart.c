/* doomstart.c - start Dooma z procesu Navi (wb_doom.dll).
 * Dotyk i klawisze idą z kepdrv przez PostMessageW do okna klasy AUIAPP (Navi). Na czas gry
 * podmieniamy procedurę tego okna: WM_MOUSE i WM_KEY lecą do okna Dooma (klasa LeafmodDoom),
 * Navi ich nie widzi. Gdy proces Dooma się skończy, przywracamy oryginalną procedurę. */
#include "ce.h"
IMPORT(CreateProcessW); IMPORT(CreateThread); IMPORT(CloseHandle); IMPORT(Sleep);
IMPORT(FindWindowW); IMPORT(SetWindowLongW); IMPORT(CallWindowProcW); IMPORT(PostMessageW);
IMPORT(WaitForSingleObject); IMPORT(OutputDebugStringW); IMPORT(FreeLibraryAndExitThread);

static void *g_self;

static u32 g_aui, g_old, g_doomwnd;
static volatile int g_busy;

static u32 hook(u32 hwnd, u32 msg, u32 wp, u32 lp)
{
    if ((msg >= 0x200 && msg <= 0x202) || msg == 0x100 || msg == 0x101) {
        if (!g_doomwnd) g_doomwnd = CE(FindWindowW, U(L"LeafmodDoom"), 0);
        if (g_doomwnd) CE(PostMessageW, g_doomwnd, msg, wp, lp);
        return 0;
    }
    return CE(CallWindowProcW, g_old, hwnd, msg, wp, lp);
}

static u32 worker(void *a)
{
    g_aui = CE(FindWindowW, U(L"AUIAPP"), 0);
    u32 pi[4] = { 0 };
    if (!CE(CreateProcessW, U(L"\\SystemSD\\doom\\doom.exe"), U(L""), 0, 0, 0, 0, 0, 0, 0, U(pi))) {
        CE(OutputDebugStringW, U(L"wb_doom: CreateProcess failed\r\n"));
        g_busy = 0; CE(FreeLibraryAndExitThread, U(g_self), 0); return 0;
    }
    if (g_aui) {
        g_old = CE(SetWindowLongW, g_aui, (u32)-4, U(hook));
        CE(OutputDebugStringW, U(g_old ? L"wb_doom: AUIAPP przejęte\r\n" : L"wb_doom: SetWindowLong failed\r\n"));
    } else CE(OutputDebugStringW, U(L"wb_doom: brak okna AUIAPP\r\n"));
    CE(WaitForSingleObject, pi[0], 0xFFFFFFFF);
    if (g_aui && g_old) CE(SetWindowLongW, g_aui, (u32)-4, g_old);
    g_doomwnd = 0;
    CE(OutputDebugStringW, U(L"wb_doom: koniec, AUIAPP oddane\r\n"));
    CE(CloseHandle, pi[0]); CE(CloseHandle, pi[1]);
    g_busy = 0;
    CE(FreeLibraryAndExitThread, U(g_self), 0);   /* następne naciśnięcie załaduje DLL od nowa */
    return 0;
}

/* wołane przy załadowaniu DLL przez przycisk leafmod (lub autostart w teście).
 * Uwaga: naciśnięcie przycisku w trakcie gry podbija licznik odwołań DLL, więc po takiej grze
 * kolejne naciśnięcie nie uruchomi Dooma aż do restartu radia. */
static void start(void)
{
    if (g_busy) return;
    g_busy = 1;
    u32 t = CE(CreateThread, 0, 0, U(worker), 0, 0, 0);
    if (t) CE(CloseHandle, t);
}

int DllMain(void *h, u32 reason, void *r)
{
    if (reason == 1) { g_self = h; start(); }
    return 1;
}
