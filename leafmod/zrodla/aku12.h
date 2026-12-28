/* aku12.h - akumulator 12 V: napięcie z CAN, stan ładowania z przetwornicy DC-DC, ostrzeżenia.
 * Sama logika (bez wywołań systemu), żeby dało się ją sprawdzić na PC na zapisie WB_CAN.TXT
 * (narzedzia/aku12_test.c). Używa jej leafspy.c (ekran "12 V", log, sygnał dla wb_alerty).
 *
 * Źródła (szyna AV-CAN radia, tabela ostatnich ramek VcanLIB):
 *   0x625 (BCM/USM) bajt 2 = napięcie 12 V w krokach 1/16 V, ważne gdy bit 4 bajtu 3 (inaczej 0xFF:
 *     brak odczytu - wywołujący podaje wtedy -1). Opis szyny Leafa zna tylko bajt 1
 *     (światła); bajt 2 rozpoznany z zachowania 25.12.2026: 11,6-11,7 V przed READY, 14,3-14,75 V
 *     zaraz po READY (DC-DC ładuje), po ~9 min spadek do 12,9 V (podtrzymanie). Do potwierdzenia
 *     multimetrem - stąd skala w konfiguracji (wb12v.cfg: skala=).
 *   0x50a bajt 0 bit 7 = READY (0x04.. przed, 0x85 po wciśnięciu READY).
 *
 * Napięcia w setnych wolta (cV), czasy w ms.
 */
#pragma once

typedef struct {
    int start_uwaga, start_alarm;      /* napięcie przed READY (pod obciążeniem zapłonu) */
    int ladowanie_min;                 /* po READY musi przekroczyć w ciągu `czas_ladowania` */
    int czas_ladowania;                /* ms */
    int niskie, wysokie;               /* w READY: za niskie (po rozruchu) / przepięcie */
    int skala;                         /* cV na 16 jednostek bajtu (100 = 1/16 V) */
} aku_cfg;

static const aku_cfg AKU_DOMYSLNE = { 1150, 1100, 1320, 40000, 1250, 1520, 100 };

enum { AKU_BRAK = 0, AKU_BEZ, AKU_LADUJE, AKU_PODTRZ, AKU_NISKO, AKU_WYSOKO };
/* alarmy (bity): każdy najwyżej raz na uruchomienie radia */
enum { AL_START_UWAGA = 1, AL_START_ALARM = 2, AL_NIE_LADUJE = 4, AL_NISKO = 8, AL_WYSOKO = 16 };
/* AL_START_ALARM także bez READY: napięcie bez ładowania poniżej start_alarm przez 30 s (zapłon bez READY
 * rozładowuje 12 V - 27.12.2026: 11,5 -> 10,4 V w 9,5 min). Ładowanie = napięcie od 13,5 V, także przy
 * zgaszonym READY (ładowanie z wtyczki: DC-DC pracuje, READY nie). */
#define AKU_LAD 1350                   /* cV: od tego DC-DC ładuje */
#define AKU_BEZ_LAD 1300               /* cV: poniżej - akumulator sam (do napięcia przed READY) */

#define AKU_NW 120                     /* punkty wykresu */
typedef struct {
    aku_cfg c;
    int ok;                            /* 0x625 kiedykolwiek widziane */
    int v;                             /* teraz, cV (0: brak) */
    int ready, ready_ok;
    int faza;                          /* 0 przed READY, 1 READY, 2 po READY (zgaszone, radio jeszcze działa) */
    int v_start;                       /* najniższe przed pierwszym READY (0: nieznane) */
    int v_szczyt;                      /* najwyższe w READY */
    int t_podtrz;                      /* s od READY do przejścia w podtrzymanie (0: jeszcze nie) */
    unsigned t_ready, t_last, t_nisko, t_wysoko, t0, t_lad, t_rozl;
    int stan;
    int alarmy, nowe;                  /* nowe: alarmy z tego kroku (do pokazania) */
    int al_kod, al_v;                  /* ostatni alarm: kod (bit) i napięcie */
    /* wykres od startu: co `w_dt` ms średnia; gdy pełny, łączy pary i podwaja odstęp */
    short w[AKU_NW]; int wn; unsigned w_dt, w_t; int w_sum, w_cnt;
} aku_t;

static void aku_init(aku_t *a, const aku_cfg *c, unsigned now)
{
    char *p = (char *)a; for (unsigned i = 0; i < sizeof(*a); i++) p[i] = 0;
    a->c = *c; a->t0 = now; a->w_dt = 10000; a->w_t = now;
}

static void aku_alarm(aku_t *a, int bit)
{
    if (a->alarmy & bit) return;
    a->alarmy |= bit; a->nowe |= bit; a->al_kod = bit; a->al_v = a->v;
}

/* jeden krok (co ~1 s): raw = bajt 2 ramki 0x625 (-1: brak ramki), rdy = READY (-1: brak 0x50a) */
static void aku_krok(aku_t *a, unsigned now, int raw, int rdy)
{
    a->nowe = 0;
    if (rdy >= 0) { a->ready_ok = 1; a->ready = rdy; }
    if (raw < 0) { a->v = 0; a->stan = AKU_BRAK; return; }
    a->ok = 1;
    int v = (raw * a->c.skala + 8) / 16;
    a->v = v;
    /* fazy */
    if (a->ready && a->faza != 1) { a->faza = 1; a->t_ready = now; if (!a->v_szczyt) a->v_szczyt = v; }
    else if (!a->ready && a->faza == 1) a->faza = 2;
    unsigned tr = now - a->t_ready;
    if (v >= AKU_LAD) a->t_lad = now ? now : 1;
    if (a->faza == 0 && v < AKU_BEZ_LAD) {
        if (!a->v_start || v < a->v_start) a->v_start = v;
    }
    if (a->faza != 1 && v < a->c.start_alarm) {          /* rozładowuje się bez READY */
        if (!a->t_rozl) a->t_rozl = now ? now : 1;
        else if (now - a->t_rozl >= 30000 && !(a->alarmy & AL_START_ALARM)) aku_alarm(a, AL_START_ALARM);
    } else a->t_rozl = 0;
    if (a->faza == 1) {
        if (v > a->v_szczyt) a->v_szczyt = v;
        /* napięcie na starcie oceniane przy READY (później już się nie zmienia) */
        if (a->v_start && !(a->alarmy & (AL_START_UWAGA | AL_START_ALARM))) {
            if (a->v_start < a->c.start_alarm) aku_alarm(a, AL_START_ALARM);
            else if (a->v_start < a->c.start_uwaga) aku_alarm(a, AL_START_UWAGA);
            if (a->nowe) a->al_v = a->v_start;
        }
        if (tr >= (unsigned)a->c.czas_ladowania && a->v_szczyt < a->c.ladowanie_min) aku_alarm(a, AL_NIE_LADUJE);
        if (tr >= 60000 && v < a->c.niskie) { if (!a->t_nisko) a->t_nisko = now; else if (now - a->t_nisko >= 30000 && !(a->alarmy & AL_NIE_LADUJE)) aku_alarm(a, AL_NISKO); }
        else a->t_nisko = 0;
        if (!a->t_podtrz && a->v_szczyt >= 1360 && v <= 1330 && tr > 60000) a->t_podtrz = tr / 1000;
    }
    if (v > a->c.wysokie) { if (!a->t_wysoko) a->t_wysoko = now; else if (now - a->t_wysoko >= 5000) aku_alarm(a, AL_WYSOKO); }
    else a->t_wysoko = 0;
    /* stan */
    if (v > a->c.wysokie) a->stan = AKU_WYSOKO;
    else if (v >= AKU_LAD) a->stan = AKU_LADUJE;
    else if (a->faza != 1) a->stan = (v >= 1270 && a->t_lad && now - a->t_lad < 600000) ? AKU_PODTRZ : AKU_BEZ;
    else if (tr >= 60000 && v < a->c.niskie) a->stan = AKU_NISKO;
    else if (v >= 1270) a->stan = AKU_PODTRZ;
    else a->stan = tr < (unsigned)a->c.czas_ladowania ? AKU_BEZ : AKU_NISKO;
    /* wykres */
    a->w_sum += v; a->w_cnt++;
    if (now - a->w_t >= a->w_dt) {
        if (a->wn == AKU_NW) {
            for (int i = 0; i < AKU_NW / 2; i++) a->w[i] = (a->w[2 * i] + a->w[2 * i + 1]) / 2;
            a->wn = AKU_NW / 2; a->w_dt *= 2;
        }
        a->w[a->wn++] = (short)(a->w_sum / a->w_cnt);
        a->w_sum = a->w_cnt = 0; a->w_t = now;
    }
    a->t_last = now;
}

/* paczka dla HA (przez wb_alerty): start, szczyt, teraz w 1/16 V (bajt), stan<<4 | alarmy&15;
 * piąty bit alarmu (przepięcie) idzie jako stan AKU_WYSOKO */
static unsigned aku_paczka(const aku_t *a)
{
    int s = a->c.skala ? a->c.skala : 100;
    unsigned vs = (a->v_start * 16 + s / 2) / s, vp = (a->v_szczyt * 16 + s / 2) / s, vn = (a->v * 16 + s / 2) / s;
    if (vs > 255) vs = 255;
    if (vp > 255) vp = 255;
    if (vn > 255) vn = 255;
    return (vs << 24) | (vp << 16) | (vn << 8) | ((unsigned)(a->stan & 15) << 4) | (unsigned)(a->alarmy & 15);
}
