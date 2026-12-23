/* doomgeneric_qy7.c - platforma doomgeneric dla nawigacji QY7 (X210ECNI.181), osobny proces doom.exe.
 * Ekran: płaszczyzna P5 (RGB565 800x480) nad nawigacją, jak ekran baterii (leafspy.c): strażnik
 * pilnuje kolejności DPPR i rejestrów P5. Klatka doomgeneric 640x400 (XRGB) -> środek ekranu.
 * Wejście: kolejka klawiszy wypełniana przez qy7_input.c (na razie brak = dema). */
#include "ce.h"
#include <stdint.h>
#include "doomgeneric.h"
#include "doomkeys.h"

IMPORT(SetKMode); IMPORT(AllocPhysMem); IMPORT(CreateThread); IMPORT(CloseHandle); IMPORT(Sleep);
IMPORT(GetTickCount); IMPORT(CeSetThreadPriority);

#define W 800
#define H 480
#define OX ((W - DOOMGENERIC_RESX) / 2)
#define OY ((H - DOOMGENERIC_RESY) / 2)
#define DU 0xfff80000u
#define R(o) (*(volatile u32 *)(DU + (o)))
#define DPPR 0x18
#define DPTSR 0x11004
#define PL(n, o) R((n) * 0x100 + (o))
#define MYPL 5
#define MYNIB (0x8 | (MYPL - 1))
#define NSAVE 40

static u32 fbphys; static volatile uint16_t *fb;
static volatile u32 g_want, g_visible;
static u32 s8[NSAVE], sdptsr; static volatile u32 mydppr, navdppr;
static u32 strip_me(u32 v) { u32 o = 0; int k = 0; for (int i = 0; i < 8; i++) { u32 nb = (v >> (i * 4)) & 0xf; if (nb == MYNIB) continue; o |= nb << (k * 4); k++; } return o; }
static u32 with_me(u32 nav) { return (strip_me(nav) << 4) | MYNIB; }
static void plane_regs(void)
{
    static const uint16_t off[] = { 0x04, 0x10, 0x14, 0x18, 0x1c, 0x30, 0x34, 0x08, 0x90 };
    const u32 val[] = { W, W, H, 0, 0, 0, 0, 0xff, 0 };
    for (int i = 0; i < 9; i++) if (PL(MYPL, off[i]) != val[i]) PL(MYPL, off[i]) = val[i];
    if (PL(MYPL, 0x20) != fbphys) PL(MYPL, 0x20) = fbphys;
    if (PL(MYPL, 0x00) != 0x4001) PL(MYPL, 0x00) = 0x4001;
}
static void plane_show(void)
{
    for (int i = 0; i < NSAVE; i++) s8[i] = PL(MYPL, i * 4);
    navdppr = strip_me(R(DPPR)); sdptsr = R(DPTSR);
    plane_regs();
    R(DPTSR) = sdptsr & ~(1u << (MYPL - 1));
    mydppr = with_me(navdppr); R(DPPR) = mydppr;
}
static void plane_hide(void)
{
    R(DPPR) = navdppr; R(DPTSR) = sdptsr;
    for (int i = NSAVE - 1; i >= 0; i--) PL(MYPL, i * 4) = s8[i];
}
static u32 keeper(void *arg)
{
    CE(SetKMode, 1);
    for (;;) {
        if (g_want != g_visible) {
            if (g_want) { plane_show(); g_visible = 1; } else { g_visible = 0; plane_hide(); }
        }
        if (g_visible) {
            u32 d = R(DPPR);
            if (d != mydppr) {
                u32 mask = 0;
                for (int i = 0; i < 8; i++) if (((d ^ mydppr) >> (i * 4)) & 0xf) mask |= 0xfu << (i * 4);
                navdppr = (navdppr & ~mask) | (d & mask);
                mydppr = with_me(navdppr); R(DPPR) = mydppr;
            }
            if (R(DPTSR) & (1u << (MYPL - 1))) R(DPTSR) &= ~(1u << (MYPL - 1));
            plane_regs();
        }
        CE(Sleep, 2);
    }
    return 0;
}

void qy7_on_exit(void)
{
    if (g_visible) { g_want = 0; for (int i = 0; i < 100 && g_visible; i++) CE(Sleep, 10); }
}

/* ---------------- wejście: kolejka (qy7_input.c ją wypełnia) ---------------- */
#define KQ 32
static volatile uint16_t kq[KQ]; static volatile u32 kq_w, kq_r;
void qy7_key(int pressed, unsigned char key)
{
    u32 w = kq_w; if (w - kq_r >= KQ) return;
    kq[w % KQ] = (pressed ? 0x100 : 0) | key; kq_w = w + 1;
}
int DG_GetKey(int *pressed, unsigned char *key)
{
    if (kq_r == kq_w) return 0;
    uint16_t v = kq[kq_r % KQ]; kq_r++;
    *pressed = v >> 8; *key = v & 0xff;
    return 1;
}
extern void qy7_input_start(void);

void DG_Init(void)
{
    CE(SetKMode, 1);
    printf("qy7: DU P1 %ux%u\n", (unsigned)PL(1, 0x10), (unsigned)PL(1, 0x14));
    u32 phys = 0, va = CE(AllocPhysMem, W * H * 2, 0x04 | 0x200, 0, 0, U(&phys));
    if (!va || !phys) { printf("qy7: AllocPhysMem failed\n"); exit(1); }
    fbphys = phys & 0x1ffffff0u; fb = (volatile uint16_t *)(0xa0000000u | fbphys);
    for (int i = 0; i < W * H; i++) fb[i] = 0;
    u32 h = CE(CreateThread, 0, 0, U(keeper), 0, 0, 0);
    if (h) { CE(CeSetThreadPriority, h, 150); CE(CloseHandle, h); }
    g_want = 1;
    qy7_input_start();
}

void DG_DrawFrame(void)
{
    const uint32_t *s = DG_ScreenBuffer;
    for (int y = 0; y < DOOMGENERIC_RESY; y++) {
        volatile uint16_t *d = fb + (OY + y) * W + OX;
        for (int x = 0; x < DOOMGENERIC_RESX; x++) {
            uint32_t p = *s++;
            d[x] = ((p >> 8) & 0xf800) | ((p >> 5) & 0x07e0) | ((p >> 3) & 0x001f);
        }
    }
}
void DG_SleepMs(uint32_t ms) { CE(Sleep, ms); }
uint32_t DG_GetTicksMs(void) { return CE0(GetTickCount); }
void DG_SetWindowTitle(const char *t) { }

u32 qy7_hinst;
int WinMainCRTStartup(u32 inst, u32 prev, u32 cmd, u32 show)
{
    qy7_hinst = inst;
    static char *argv[] = { "doom", "-iwad", "\\SystemSD\\doom\\doom1.wad", 0 };
    printf("=== doom.exe (leafmod, doomgeneric) start\n");
    doomgeneric_Create(3, argv);
    for (;;) doomgeneric_Tick();
    return 0;
}
