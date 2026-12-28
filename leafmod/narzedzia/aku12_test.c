/* aku12_test.c - logika akumulatora 12 V (zrodla/aku12.h) na zapisie WB_CAN.TXT z karty.
 *   cc -O2 -I zrodla -o /tmp/aku12_test narzedzia/aku12_test.c && /tmp/aku12_test WB_CAN.TXT
 * Wypisuje zmiany stanu, alarmy i podsumowanie (jak ekran "12 V" w radiu). */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "aku12.h"
static const char *ST[] = { "brak danych", "bez ładowania", "ładowanie", "podtrzymanie", "za niskie", "przepięcie" };
int main(int argc, char **argv)
{
    if (argc < 2) { fprintf(stderr, "użycie: aku12_test WB_CAN.TXT\n"); return 2; }
    FILE *f = fopen(argv[1], "r"); if (!f) { perror(argv[1]); return 1; }
    aku_t a; aku_init(&a, &AKU_DOMYSLNE, 0);
    char l[256]; int raw = -1, rdy = -1, stan = -1; unsigned tk = 0, t = 0;
    while (fgets(l, sizeof l, f)) {
        unsigned tt, id, v; char hx[17];
        if (!strncmp(l, "===", 3)) {                                    /* nowa sesja radia */
            if (a.ok) printf("start %.2f V  szczyt %.2f V  podtrz. po %d s  alarmy 0x%02x\n", a.v_start / 100.0, a.v_szczyt / 100.0, a.t_podtrz, a.alarmy);
            printf("%s", l); aku_init(&a, &AKU_DOMYSLNE, 0); raw = rdy = -1; stan = -1; tk = 0; continue;
        }
        if (sscanf(l, "%u %x %u %16s", &tt, &id, &v, hx) != 4 || strlen(hx) != 16) continue;
        unsigned char b[8]; for (int i = 0; i < 8; i++) { unsigned x; sscanf(hx + 2 * i, "%2x", &x); b[i] = x; }
        t = tt;
        while (tk + 1000 <= t) {                 /* krok co sekundę, jak worker w radiu */
            tk += 1000; aku_krok(&a, tk, raw, rdy);
            if (a.stan != stan) { printf("%6.1f s  %-14s %5.2f V\n", tk / 1000.0, ST[a.stan], a.v / 100.0); stan = a.stan; }
            if (a.nowe) printf("%6.1f s  ALARM 0x%02x (%.2f V)\n", tk / 1000.0, a.al_kod, a.al_v / 100.0);
        }
        if (id == 0x625) raw = v && (b[3] & 0x10) ? b[2] : -1;
        if (id == 0x50a) rdy = v ? (b[0] >> 7) & 1 : -1;
    }
    printf("start %.2f V  szczyt %.2f V  teraz %.2f V  podtrzymanie po %d s  alarmy 0x%02x  paczka %08x  wykres %d pkt co %u s\n",
           a.v_start / 100.0, a.v_szczyt / 100.0, a.v / 100.0, a.t_podtrz, a.alarmy, aku_paczka(&a), a.wn, a.w_dt / 1000);
    return 0;
}
