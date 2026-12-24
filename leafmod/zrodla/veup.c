/* veup.c (wb_veup.dll) - po odblokowaniu karty z menu ustawia żądanie aktualizacji oprogramowania,
 * tak jak robi to fabryczne menu: rekord VEUP w pamięci radia (blok 0x42 = 0x3B0000), słowo
 * +0x10 = 0x5A. Przy następnym uruchomieniu radio startuje w trybie aktualizacji z obrazu B
 * karty, a tam wblock.exe (samoblokada) zakłada hasło z powrotem i sam wychodzi z trybu
 * aktualizacji (fabryczne Yes programu UpdateMng kasuje to słowo).
 *
 * Robi dokładnie to, co fabryczny kod NaviSetCC.dll (0x02e47e8c / 0x02e47edc / 0x02e482d2 w .181):
 * odczyt bloku 66 przez FMD1: (IOCTL 0x80112000), +0x10 = 0x005A, suma bajtów 0..0xFF jako u16
 * pod +0x100, kasowanie bloku (0x8011200c, {66, 1}), zapis 0x102 B (0x80112004), potem
 * ponowny odczyt i porównanie. Zmienia tylko ten rekord i tylko gdy ma nagłówek "VEUP".
 * NaviSetCC działa w innym procesie niż Navi.exe, dlatego nie wołamy jego funkcji.
 * Ładowany z łatki Navi.exe (card_unlock.py --veup) zaraz po zdjęciu hasła. Log: \SystemSD\wbveup.log.
 * SPDX-License-Identifier: GPL-3.0-or-later */
#include "ce.h"
IMPORT(CreateThread); IMPORT(FreeLibraryAndExitThread); IMPORT(CloseHandle); IMPORT(Sleep);
IMPORT(CreateFileW); IMPORT(WriteFile); IMPORT(SetFilePointer); IMPORT(FlushFileBuffers);
IMPORT(DeviceIoControl); IMPORT(GetLastError);

#define FMD_READ   0x80112000u
#define FMD_WRITE  0x80112004u
#define FMD_ERASE  0x8011200cu
#define VEUP_BLOCK 66
#define VEUP_LEN   0x102

static void *g_self; static u32 g_log = 0xFFFFFFFF;
static void lg(const char *s, u32 v)
{
    char b[96]; int n = 0; while (s[n] && n < 60) { b[n] = s[n]; n++; }
    b[n++] = ' '; b[n++] = '0'; b[n++] = 'x';
    for (int i = 7; i >= 0; i--) { u32 d = (v >> (i * 4)) & 15; b[n++] = d < 10 ? '0' + d : 'a' + d - 10; }
    b[n++] = '\r'; b[n++] = '\n'; u32 w;
    if (g_log != 0xFFFFFFFF) { CE(WriteFile, g_log, U(b), n, U(&w), 0); CE(FlushFileBuffers, g_log); }
}
static unsigned char g_buf[0x110], g_chk[0x110];
static u32 fmd_read(u32 h, unsigned char *out)
{
    u32 in[2] = { VEUP_BLOCK, 0 }, got = 0;
    for (int i = 0; i < VEUP_LEN; i++) out[i] = 0;
    u32 ok = CE(DeviceIoControl, h, FMD_READ, U(in), 8, U(out), VEUP_LEN, U(&got), 0);
    if (!ok) lg("odczyt blad", CE0(GetLastError));
    return ok && got == VEUP_LEN;
}
static u32 worker(void *arg)
{
    g_log = CE(CreateFileW, U(L"\\SystemSD\\wbveup.log"), 0x40000000, 1, 0, 4, 0x80, 0);
    if (g_log != 0xFFFFFFFF) CE(SetFilePointer, g_log, 0, 0, 2);
    lg("=== wb_veup start", 0);
    CE(Sleep, 300);
    u32 h = CE(CreateFileW, U(L"FMD1:"), 0xC0000000u, 0, 0, 0, 0, 0);
    if (h == 0xFFFFFFFF) { lg("FMD1 open blad", CE0(GetLastError)); goto koniec; }
    if (!fmd_read(h, g_buf)) { lg("odczyt VEUP nieudany - nic nie zmieniam", 0); goto zamknij; }
    lg("tag", g_buf[0] | g_buf[1] << 8 | g_buf[2] << 16 | (u32)g_buf[3] << 24);
    lg("+0x10 przed", g_buf[0x10] | g_buf[0x11] << 8);
    if (!(g_buf[0] == 'V' && g_buf[1] == 'E' && g_buf[2] == 'U' && g_buf[3] == 'P')) {
        lg("brak naglowka VEUP - nic nie zmieniam", 0); goto zamknij;
    }
    if (g_buf[0x10] == 0x5A && g_buf[0x11] == 0) { lg("zadanie juz ustawione", 0); goto zamknij; }
    g_buf[0x10] = 0x5A; g_buf[0x11] = 0;
    u32 sum = 0; for (int i = 0; i < 0x100; i++) sum += g_buf[i];
    g_buf[0x100] = sum & 0xFF; g_buf[0x101] = (sum >> 8) & 0xFF;
    int ok = 0;
    for (int proba = 0; proba < 5 && !ok; proba++) {
        u32 er[2] = { VEUP_BLOCK, 1 };
        if (!CE(DeviceIoControl, h, FMD_ERASE, U(er), 8, 0, 0, 0, 0)) { lg("kasowanie blad", CE0(GetLastError)); continue; }
        u32 len = VEUP_LEN, wr[4] = { VEUP_BLOCK, VEUP_LEN, U(g_buf), U(&len) };
        if (!CE(DeviceIoControl, h, FMD_WRITE, U(wr), 16, 0, 0, 0, 0)) { lg("zapis blad", CE0(GetLastError)); continue; }
        if (fmd_read(h, g_chk)) {
            ok = 1; for (int i = 0; i < VEUP_LEN; i++) if (g_chk[i] != g_buf[i]) { ok = 0; break; }
        }
        lg(ok ? "zapis VEUP ok, proba" : "weryfikacja nieudana, proba", proba);
    }
zamknij:
    CE(CloseHandle, h);
koniec:
    if (g_log != 0xFFFFFFFF) CE(CloseHandle, g_log);
    CE(FreeLibraryAndExitThread, U(g_self), 0);
    return 0;
}
int DllMain(void *hinst, u32 reason, void *reserved)
{
    if (reason == 1) { g_self = hinst; u32 t = CE(CreateThread, 0, 0, U(worker), 0, 0, 0); if (t) CE(CloseHandle, t); }
    return 1;
}
