/* qy7_input.c - sterowanie Doomem z dotyku QY7 (jeden palec).
 * Pełnoekranowe okno GWES na wierzchu łapie dotyk (obraz rysuje płaszczyzna P5, okno nic nie maluje).
 *
 * Ekran 800x480 podzielony na strefy:
 *   ┌────────┬─────────────────────────────┬────────┐
 *   │  ESC   │                             │ BROŃ   │  rogi 120x80: menu / następna broń
 *   ├────────┤  przód (+skręt w narożnych  ├────────┤
 *   │ w lewo │  częściach)                 │w prawo │
 *   │        │      ŚRODEK: strzał+użyj    │        │
 *   │        │  tył                        │        │
 *   └────────┴─────────────────────────────┴────────┘
 * Strefa liczona z pozycji palca względem środka; przeciągnięcie zmienia kierunek bez puszczania.
 * Środek = ogień + użyj (drzwi) + Enter/y (menu). Klawisz panelu (MAP) = ESC. */
#include "ce.h"
#include "doomkeys.h"

IMPORT(RegisterClassW); IMPORT(CreateWindowExW); IMPORT(DefWindowProcW); IMPORT(GetMessageW);
IMPORT(DispatchMessageW); IMPORT(SetForegroundWindow); IMPORT(CreateThread); IMPORT(CloseHandle);
IMPORT(SetCapture); IMPORT(ShowWindow);

extern void qy7_key(int pressed, unsigned char key);
extern u32 qy7_hinst;
extern int printf(const char *, ...);

#define B_UP    1
#define B_DOWN  2
#define B_LEFT  4
#define B_RIGHT 8
#define B_FIRE  16
#define B_ESC   32
#define B_WEAP  64

static u32 held;
static int weapon = 1;

static u32 zone(int x, int y)
{
    if (y < 80 && x < 120) return B_ESC;
    if (y < 80 && x >= 680) return B_WEAP;
    int dx = x - 400, dy = y - 240;
    u32 b = 0;
    if (x < 160) b |= B_LEFT; else if (x >= 640) b |= B_RIGHT;
    else if (dx < -110) b |= B_LEFT; else if (dx > 110) b |= B_RIGHT;
    if (dy < -70) b |= B_UP; else if (dy > 70) b |= B_DOWN;
    if (!b) b = B_FIRE;
    return b;
}

static void apply(u32 now)
{
    u32 ch = now ^ held;
    if (ch & B_UP)    qy7_key(!!(now & B_UP), KEY_UPARROW);
    if (ch & B_DOWN)  qy7_key(!!(now & B_DOWN), KEY_DOWNARROW);
    if (ch & B_LEFT)  qy7_key(!!(now & B_LEFT), KEY_LEFTARROW);
    if (ch & B_RIGHT) qy7_key(!!(now & B_RIGHT), KEY_RIGHTARROW);
    if (ch & B_FIRE) {
        int p = !!(now & B_FIRE);
        qy7_key(p, KEY_FIRE); qy7_key(p, KEY_USE); qy7_key(p, KEY_ENTER); qy7_key(p, 'y');
    }
    if (ch & B_ESC) qy7_key(!!(now & B_ESC), KEY_ESCAPE);
    if ((ch & B_WEAP) && (now & B_WEAP)) {
        weapon = weapon % 7 + 1;
        qy7_key(1, '0' + weapon); qy7_key(0, '0' + weapon);
    }
    held = now;
}

static u32 wndproc(u32 hwnd, u32 msg, u32 wp, u32 lp)
{
    int x = (short)(lp & 0xffff), y = (short)(lp >> 16);
    switch (msg) {
    case 0x0201: /* WM_LBUTTONDOWN */
        CE(SetCapture, hwnd);
        apply(zone(x, y)); return 0;
    case 0x0200: /* WM_MOUSEMOVE */
        if (wp & 1) { u32 z = zone(x, y); if (z & (B_ESC | B_WEAP)) z = held & (B_ESC | B_WEAP) ? held : z; apply(z); }
        return 0;
    case 0x0202: /* WM_LBUTTONUP */
        CE(SetCapture, 0);
        apply(0); return 0;
    case 0x0100: case 0x0101: /* klawisz z panelu (np. MAP) -> ESC = menu Dooma */
        qy7_key(msg == 0x0100, KEY_ESCAPE); return 0;
    case 0x0014: /* WM_ERASEBKGND */
        return 1;
    }
    return CE(DefWindowProcW, hwnd, msg, wp, lp);
}

static u32 input_thread(void *a)
{
    u32 wc[10] = { 0, U(wndproc), 0, 0, qy7_hinst, 0, 0, 0, 0, U(L"LeafmodDoom") };
    CE(RegisterClassW, U(wc));
    /* WS_POPUP|WS_VISIBLE, WS_EX_TOPMOST */
    u32 hwnd = CE(CreateWindowExW, 0x8, U(L"LeafmodDoom"), U(L"Doom"), 0x90000000u, 0, 0, 800, 480, 0, 0, qy7_hinst, 0);
    printf("qy7: okno dotyku %x\n", hwnd);
    if (!hwnd) return 0;
    CE(ShowWindow, hwnd, 5);
    CE(SetForegroundWindow, hwnd);
    u32 msg[7];
    while ((int)CE(GetMessageW, U(msg), 0, 0, 0) > 0) CE(DispatchMessageW, U(msg));
    return 0;
}

void qy7_input_start(void)
{
    u32 h = CE(CreateThread, 0, 0, U(input_thread), 0, 0, 0);
    if (h) CE(CloseHandle, h);
}
