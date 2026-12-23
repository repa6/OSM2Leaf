/* qy7libc.c - minimalna biblioteka C dla doomgeneric na QY7 (WinCE 5, SH-4), bez glibc.
 * Alokacja: coredll malloc/realloc/calloc/free. Pliki: CreateFileW; ścieżki względne trafiają do
 * \SystemSD\doom\, '/' zamieniane na '\'. stdout/stderr -> \SystemSD\doom\doom.log.
 * printf-y i sscanf własne (varargs gcc i MS SH-4 się różnią, więc nie wołamy CRT radia). */
#include "ce.h"
#include <stdarg.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <ctype.h>
#include <errno.h>
#include <sys/stat.h>

IMPORT(malloc); IMPORT(free); IMPORT(realloc); IMPORT(calloc);
IMPORT(CreateFileW); IMPORT(ReadFile); IMPORT(WriteFile); IMPORT(SetFilePointer); IMPORT(CloseHandle);
IMPORT(CreateDirectoryW); IMPORT(DeleteFileW); IMPORT(MoveFileW); IMPORT(TerminateProcess);
IMPORT(FlushFileBuffers); IMPORT(OutputDebugStringW);

/* ---------------- pamięć ----------------
 * Małe bloki: malloc z coredll. Duże (>= 64 KB): VirtualAlloc, bo duży malloc z coredll
 * zawieszał system w emulatorze. Nagłówek 8 B: rozmiar + rodzaj. */
IMPORT(VirtualAlloc); IMPORT(VirtualFree);
#define BIG (64 * 1024)
typedef struct { u32 size, kind; } MH;
void *malloc(size_t n)
{
    MH *h;
    if (n >= BIG) { h = (MH *)CE(VirtualAlloc, 0, n + sizeof(MH), 0x3000, 4); if (!h) return 0; h->kind = 'V'; }
    else { h = (MH *)CE(malloc, n + sizeof(MH)); if (!h) return 0; h->kind = 'M'; }
    h->size = n;
    return h + 1;
}
void free(void *p)
{
    if (!p) return;
    MH *h = (MH *)p - 1;
    if (h->kind == 'V') CE(VirtualFree, U(h), 0, 0x8000); else CE(free, U(h));
}
void *calloc(size_t a, size_t b)
{
    size_t n = a * b; void *p = malloc(n);
    if (p) { unsigned char *c = p; for (size_t i = 0; i < n; i++) c[i] = 0; }
    return p;
}
void *realloc(void *p, size_t n)
{
    if (!p) return malloc(n);
    MH *h = (MH *)p - 1;
    if (n <= h->size) return p;
    void *q = malloc(n);
    if (!q) return 0;
    unsigned char *d = q, *s = p; for (size_t i = 0; i < h->size; i++) d[i] = s[i];
    free(p);
    return q;
}

/* ---------------- string ---------------- */
void *memcpy(void *d, const void *s, size_t n)
{
    unsigned char *a = d; const unsigned char *b = s;
    if (!(((u32)a | (u32)b | n) & 3)) { u32 *x = d; const u32 *y = s; for (size_t i = 0; i < n / 4; i++) x[i] = y[i]; return d; }
    while (n--) *a++ = *b++;
    return d;
}
void *memmove(void *d, const void *s, size_t n)
{
    unsigned char *a = d; const unsigned char *b = s;
    if (a < b) while (n--) *a++ = *b++; else { a += n; b += n; while (n--) *--a = *--b; }
    return d;
}
void *memset(void *d, int c, size_t n)
{
    unsigned char *a = d;
    if (!(((u32)a | n) & 3)) { u32 v = (c & 255) * 0x01010101u; u32 *x = d; for (size_t i = 0; i < n / 4; i++) x[i] = v; return d; }
    while (n--) *a++ = c;
    return d;
}
int memcmp(const void *a, const void *b, size_t n) { const unsigned char *x = a, *y = b; for (; n; n--, x++, y++) if (*x != *y) return *x - *y; return 0; }
size_t strlen(const char *s) { size_t n = 0; while (s[n]) n++; return n; }
int strcmp(const char *a, const char *b) { while (*a && *a == *b) { a++; b++; } return (unsigned char)*a - (unsigned char)*b; }
int strncmp(const char *a, const char *b, size_t n) { for (; n; n--, a++, b++) { if (*a != *b) return (unsigned char)*a - (unsigned char)*b; if (!*a) return 0; } return 0; }
int toupper(int c) { return c >= 'a' && c <= 'z' ? c - 32 : c; }
int tolower(int c) { return c >= 'A' && c <= 'Z' ? c + 32 : c; }
int strcasecmp(const char *a, const char *b) { while (*a && tolower(*a) == tolower(*b)) { a++; b++; } return tolower((unsigned char)*a) - tolower((unsigned char)*b); }
int strncasecmp(const char *a, const char *b, size_t n) { for (; n; n--, a++, b++) { int x = tolower((unsigned char)*a), y = tolower((unsigned char)*b); if (x != y) return x - y; if (!x) return 0; } return 0; }
char *strchr(const char *s, int c) { for (;; s++) { if (*s == (char)c) return (char *)s; if (!*s) return 0; } }
char *strrchr(const char *s, int c) { const char *r = 0; for (;; s++) { if (*s == (char)c) r = s; if (!*s) return (char *)r; } }
char *strstr(const char *h, const char *n) { size_t k = strlen(n); if (!k) return (char *)h; for (; *h; h++) if (!strncmp(h, n, k)) return (char *)h; return 0; }
char *strncpy(char *d, const char *s, size_t n) { size_t i = 0; for (; i < n && s[i]; i++) d[i] = s[i]; for (; i < n; i++) d[i] = 0; return d; }
char *strcpy(char *d, const char *s) { char *r = d; while ((*d++ = *s++)); return r; }
char *strcat(char *d, const char *s) { strcpy(d + strlen(d), s); return d; }
char *strdup(const char *s) { size_t n = strlen(s) + 1; char *d = malloc(n); if (d) memcpy(d, s, n); return d; }

/* ---------------- ctype (z -D__NO_CTYPE: prawdziwe funkcje) ---------------- */
int isspace(int c) { return c == ' ' || (c >= 9 && c <= 13); }
int isdigit(int c) { return c >= '0' && c <= '9'; }
int isalpha(int c) { return (c | 32) >= 'a' && (c | 32) <= 'z'; }
int isalnum(int c) { return isalpha(c) || isdigit(c); }
int isupper(int c) { return c >= 'A' && c <= 'Z'; }
int islower(int c) { return c >= 'a' && c <= 'z'; }
int isxdigit(int c) { return isdigit(c) || ((c | 32) >= 'a' && (c | 32) <= 'f'); }
int isprint(int c) { return c >= 32 && c < 127; }
int ispunct(int c) { return isprint(c) && !isalnum(c) && c != ' '; }

/* ---------------- liczby ---------------- */
int abs(int x) { return x < 0 ? -x : x; }
double fabs(double x) { return x < 0 ? -x : x; }
int atoi(const char *s) { return (int)strtol(s, 0, 10); }
long strtol(const char *s, char **end, int base)
{
    while (isspace((unsigned char)*s)) s++;
    int neg = 0; if (*s == '+' || *s == '-') neg = *s++ == '-';
    if ((!base || base == 16) && s[0] == '0' && (s[1] | 32) == 'x') { s += 2; base = 16; }
    else if (!base && s[0] == '0') base = 8; else if (!base) base = 10;
    long v = 0;
    for (;; s++) {
        int d = isdigit((unsigned char)*s) ? *s - '0' : isalpha((unsigned char)*s) ? (*s | 32) - 'a' + 10 : 99;
        if (d >= base) break;
        v = v * base + d;
    }
    if (end) *end = (char *)s;
    return neg ? -v : v;
}
double strtod(const char *s, char **end)
{
    while (isspace((unsigned char)*s)) s++;
    int neg = 0; if (*s == '+' || *s == '-') neg = *s++ == '-';
    double v = 0, f = 0.1;
    while (isdigit((unsigned char)*s)) v = v * 10 + (*s++ - '0');
    if (*s == '.') { s++; while (isdigit((unsigned char)*s)) { v += (*s++ - '0') * f; f *= 0.1; } }
    if (end) *end = (char *)s;
    return neg ? -v : v;
}
double atof(const char *s) { return strtod(s, 0); }

static int g_errno;
int *__errno_location(void) { return &g_errno; }

/* ---------------- pliki ---------------- */
typedef struct { u32 h; int err, eof, std; } QF;
static QF qf_out = { 0xFFFFFFFF, 0, 0, 1 }, qf_err = { 0xFFFFFFFF, 0, 0, 2 };
FILE *stdout = (FILE *)&qf_out, *stderr = (FILE *)&qf_err;
static u32 g_log = 0xFFFFFFFF;

static void wpath(const char *p, WCHAR *w)
{
    int n = 0;
    if (!(p[0] == '\\' || p[0] == '/')) { const char *b = "\\SystemSD\\doom\\"; while (*b) w[n++] = *b++; if (p[0] == '.' && (p[1] == '/' || p[1] == '\\')) p += 2; }
    for (; *p && n < 250; p++) w[n++] = *p == '/' ? '\\' : (unsigned char)*p;
    w[n] = 0;
}
static void dbg_write(const char *s, int n)
{
    WCHAR w[260]; int k = 0;
    for (int i = 0; i < n; i++) { if (k == 258 || s[i] == '\n') { w[k++] = '\n'; w[k] = 0; CE(OutputDebugStringW, U(w)); k = 0; if (s[i] == '\n') continue; } w[k++] = (unsigned char)s[i]; }
    if (k) { w[k] = 0; CE(OutputDebugStringW, U(w)); }
}
static void log_write(const char *s, int n)
{
    dbg_write(s, n);
    if (g_log == 0xFFFFFFFF) {
        g_log = CE(CreateFileW, U(L"\\SystemSD\\doom\\doom.log"), 0x40000000, 1, 0, 2, 0x80, 0);
        if (g_log == 0xFFFFFFFF) return;
    }
    u32 wr; CE(WriteFile, g_log, U(s), n, U(&wr), 0);
}
void qy7_log_flush(void) { if (g_log != 0xFFFFFFFF) CE(FlushFileBuffers, g_log); }

FILE *fopen(const char *path, const char *mode)
{
    WCHAR w[256]; wpath(path, w);
    int wr = strchr(mode, 'w') != 0, ap = strchr(mode, 'a') != 0, plus = strchr(mode, '+') != 0;
    u32 acc = (wr || ap || plus) ? 0xC0000000u : 0x80000000u;
    u32 disp = wr ? 2 /*CREATE_ALWAYS*/ : ap ? 4 /*OPEN_ALWAYS*/ : 3 /*OPEN_EXISTING*/;
    u32 h = CE(CreateFileW, U(w), acc, 1, 0, disp, 0x80, 0);
    if (h == 0xFFFFFFFF) { g_errno = ENOENT; return 0; }
    if (ap) CE(SetFilePointer, h, 0, 0, 2);
    QF *f = malloc(sizeof(QF)); f->h = h; f->err = f->eof = f->std = 0;
    return (FILE *)f;
}
int fclose(FILE *fp) { QF *f = (QF *)fp; if (!f || f->std) return 0; CE(CloseHandle, f->h); free(f); return 0; }
size_t fread(void *buf, size_t sz, size_t n, FILE *fp)
{
    QF *f = (QF *)fp; u32 got = 0, want = sz * n;
    if (!want) return 0;
    if (!CE(ReadFile, f->h, U(buf), want, U(&got), 0)) { f->err = 1; return 0; }
    if (got < want) f->eof = 1;
    return got / sz;
}
size_t fwrite(const void *buf, size_t sz, size_t n, FILE *fp)
{
    QF *f = (QF *)fp; u32 wr = 0;
    if (f->std) { log_write(buf, sz * n); return n; }
    CE(WriteFile, f->h, U(buf), sz * n, U(&wr), 0);
    return sz ? wr / sz : 0;
}
int fseek(FILE *fp, long off, int wh) { QF *f = (QF *)fp; f->eof = 0; return CE(SetFilePointer, f->h, (u32)off, 0, wh) == 0xFFFFFFFF ? -1 : 0; }
int fseeko64(FILE *fp, long long off, int wh) { return fseek(fp, (long)off, wh); }
long ftell(FILE *fp) { QF *f = (QF *)fp; return (long)CE(SetFilePointer, f->h, 0, 0, 1); }
int fflush(FILE *fp) { QF *f = (QF *)fp; if (f && f->std) qy7_log_flush(); return 0; }
int feof(FILE *fp) { return ((QF *)fp)->eof; }
int ferror(FILE *fp) { return ((QF *)fp)->err; }
int fputc(int c, FILE *fp) { char b = c; fwrite(&b, 1, 1, fp); return c; }
int putc(int c, FILE *fp) { return fputc(c, fp); }
int putchar(int c) { return fputc(c, stdout); }
int fputs(const char *s, FILE *fp) { fwrite(s, 1, strlen(s), fp); return 0; }
int puts(const char *s) { fputs(s, stdout); fputc('\n', stdout); return 0; }
int fgetc(FILE *fp) { unsigned char b; return fread(&b, 1, 1, fp) == 1 ? b : EOF; }
int getc(FILE *fp) { return fgetc(fp); }
char *fgets(char *s, int n, FILE *fp) { int i = 0; while (i < n - 1) { int c = fgetc(fp); if (c == EOF) break; s[i++] = c; if (c == '\n') break; } s[i] = 0; return i ? s : 0; }
int remove(const char *p) { WCHAR w[256]; wpath(p, w); return CE(DeleteFileW, U(w)) ? 0 : -1; }
int rename(const char *a, const char *b) { WCHAR x[256], y[256]; wpath(a, x); wpath(b, y); CE(DeleteFileW, U(y)); return CE(MoveFileW, U(x), U(y)) ? 0 : -1; }
int mkdir(const char *p, mode_t m) { WCHAR w[256]; wpath(p, w); return CE(CreateDirectoryW, U(w), 0) ? 0 : -1; }
int system(const char *c) { return -1; }
char *getenv(const char *n) { return 0; }

void exit(int code)
{
    extern void qy7_on_exit(void);
    qy7_on_exit();
    qy7_log_flush();
    CE(TerminateProcess, 0x42, code);       /* GetCurrentProcess() w CE = 0x42 */
    for (;;);
}
void abort(void) { exit(3); }

/* ---------------- printf ---------------- */
typedef struct { char *p; size_t n, len; } SB;
static void sb_put(SB *b, char c) { if (b->len + 1 < b->n) b->p[b->len] = c; b->len++; }
static void sb_num(SB *b, unsigned long long v, int base, int upper, int neg, int width, int zero, int left, int prec)
{
    char t[24]; int n = 0; const char *dg = upper ? "0123456789ABCDEF" : "0123456789abcdef";
    if (v >> 32) { do { t[n++] = dg[v % base]; v /= base; } while (v); }
    else { u32 w = (u32)v, bb = base; do { t[n++] = dg[w % bb]; w /= bb; } while (w); }
    while (n < prec) t[n++] = '0';
    int len = n + neg, pad = width > len ? width - len : 0;
    if (!left && !zero) while (pad-- > 0) sb_put(b, ' ');
    if (neg) sb_put(b, '-');
    if (!left && zero) while (pad-- > 0) sb_put(b, '0');
    while (n) sb_put(b, t[--n]);
    if (left) while (pad-- > 0) sb_put(b, ' ');
}
int vsnprintf(char *out, size_t n, const char *f, va_list ap)
{
    SB b = { out, n, 0 };
    for (; *f; f++) {
        if (*f != '%') { sb_put(&b, *f); continue; }
        f++;
        int left = 0, zero = 0, width = 0, prec = -1, lng = 0;
        for (;; f++) { if (*f == '-') left = 1; else if (*f == '0') zero = 1; else if (*f == '+' || *f == ' ' || *f == '#') ; else break; }
        if (*f == '*') { width = va_arg(ap, int); f++; } else while (isdigit((unsigned char)*f)) width = width * 10 + (*f++ - '0');
        if (*f == '.') { f++; prec = 0; if (*f == '*') { prec = va_arg(ap, int); f++; } else while (isdigit((unsigned char)*f)) prec = prec * 10 + (*f++ - '0'); }
        while (*f == 'l' || *f == 'h' || *f == 'z' || *f == 'j' || *f == 't') { if (*f == 'l') lng++; f++; }
        switch (*f) {
        case 'd': case 'i': { long long v = lng >= 2 ? va_arg(ap, long long) : va_arg(ap, int);
            sb_num(&b, v < 0 ? -v : v, 10, 0, v < 0, width, zero, left, prec); break; }
        case 'u': case 'x': case 'X': case 'o': { unsigned long long v = lng >= 2 ? va_arg(ap, unsigned long long) : va_arg(ap, unsigned);
            sb_num(&b, v, *f == 'u' ? 10 : *f == 'o' ? 8 : 16, *f == 'X', 0, width, zero, left, prec); break; }
        case 'p': sb_put(&b, '0'); sb_put(&b, 'x'); sb_num(&b, (u32)va_arg(ap, void *), 16, 0, 0, 8, 1, 0, -1); break;
        case 'c': sb_put(&b, (char)va_arg(ap, int)); break;
        case 's': { const char *s = va_arg(ap, const char *); if (!s) s = "(null)";
            int l = strlen(s); if (prec >= 0 && l > prec) l = prec;
            int pad = width > l ? width - l : 0;
            if (!left) while (pad-- > 0) sb_put(&b, ' ');
            for (int i = 0; i < l; i++) sb_put(&b, s[i]);
            if (left) while (pad-- > 0) sb_put(&b, ' ');
            break; }
        case 'f': case 'g': case 'e': { double v = va_arg(ap, double); int neg = v < 0; if (neg) v = -v;
            if (prec < 0) prec = 6; u32 ip = v > 4e9 ? 4000000000u : (u32)v; double fr = v - (double)ip;
            sb_num(&b, ip, 10, 0, neg, 0, 0, 0, -1);
            if (prec) { sb_put(&b, '.'); for (int i = 0; i < prec; i++) { fr *= 10; int d = (int)fr; sb_put(&b, '0' + d); fr -= d; } }
            break; }
        case '%': sb_put(&b, '%'); break;
        default: sb_put(&b, '%'); if (*f) sb_put(&b, *f); else f--; break;
        }
    }
    if (n) out[b.len < n ? b.len : n - 1] = 0;
    return b.len;
}
int snprintf(char *o, size_t n, const char *f, ...) { va_list a; va_start(a, f); int r = vsnprintf(o, n, f, a); va_end(a); return r; }
int sprintf(char *o, const char *f, ...) { va_list a; va_start(a, f); int r = vsnprintf(o, 0x7fffffff, f, a); va_end(a); return r; }
int vsprintf(char *o, const char *f, va_list a) { return vsnprintf(o, 0x7fffffff, f, a); }
int vfprintf(FILE *fp, const char *f, va_list a) { char b[1024]; int r = vsnprintf(b, sizeof(b), f, a); fwrite(b, 1, r < (int)sizeof(b) ? r : (int)sizeof(b) - 1, fp); return r; }
int fprintf(FILE *fp, const char *f, ...) { va_list a; va_start(a, f); int r = vfprintf(fp, f, a); va_end(a); return r; }
int printf(const char *f, ...) { va_list a; va_start(a, f); int r = vfprintf(stdout, f, a); va_end(a); return r; }
int vprintf(const char *f, va_list a) { return vfprintf(stdout, f, a); }

/* ---------------- sscanf: %d %i %x %o %s, spacje, literały ---------------- */
int vsscanf(const char *s, const char *f, va_list ap)
{
    int got = 0;
    for (; *f; f++) {
        if (isspace((unsigned char)*f)) { while (isspace((unsigned char)*s)) s++; continue; }
        if (*f != '%') { if (*s != *f) return got; s++; continue; }
        f++;
        while (*f == 'l' || *f == 'h') f++;
        if (*f == 's') { while (isspace((unsigned char)*s)) s++; char *d = va_arg(ap, char *); if (!*s) return got; while (*s && !isspace((unsigned char)*s)) *d++ = *s++; *d = 0; got++; continue; }
        int base = *f == 'd' ? 10 : *f == 'x' ? 16 : *f == 'o' ? 8 : 0;
        while (isspace((unsigned char)*s)) s++;
        if (base == 16 && s[0] == '0' && (s[1] | 32) == 'x') s += 2;
        char *e; long v = strtol(s, &e, base);
        if (e == s) return got;
        *va_arg(ap, int *) = (int)v; got++; s = e;
    }
    return got;
}
int sscanf(const char *s, const char *f, ...) { va_list a; va_start(a, f); int r = vsscanf(s, f, a); va_end(a); return r; }

/* ---------------- dzielenie 64-bit ----------------
 * libgcc z sh4-linux jest PIC (skacze przez GOT w r12), więc __udivdi3 i spółka z niej
 * wywalają się poza Linuksem. Własne wersje, tylko operacje 32-bitowe i przesunięcia. */
typedef unsigned long long u64;
static u64 udivmod64(u64 n, u64 d, u64 *rem)
{
    if (!d) { if (rem) *rem = 0; return ~0ULL; }
    if (!(n >> 32) && !(d >> 32)) { u32 a = (u32)n, b = (u32)d; if (rem) *rem = a % b; return a / b; }
    u64 q = 0, r = 0;
    for (int i = 63; i >= 0; i--) {
        r = (r << 1) | ((n >> i) & 1);
        if (r >= d) { r -= d; q |= 1ULL << i; }
    }
    if (rem) *rem = r;
    return q;
}
u64 __udivdi3(u64 a, u64 b) { return udivmod64(a, b, 0); }
u64 __umoddi3(u64 a, u64 b) { u64 r; udivmod64(a, b, &r); return r; }
long long __divdi3(long long a, long long b)
{
    int neg = (a < 0) ^ (b < 0);
    u64 q = udivmod64(a < 0 ? -(u64)a : (u64)a, b < 0 ? -(u64)b : (u64)b, 0);
    return neg ? -(long long)q : (long long)q;
}
long long __moddi3(long long a, long long b)
{
    u64 r; udivmod64(a < 0 ? -(u64)a : (u64)a, b < 0 ? -(u64)b : (u64)b, &r);
    return a < 0 ? -(long long)r : (long long)r;
}
