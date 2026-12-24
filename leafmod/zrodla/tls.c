/* tls.c - HTTPS GET przez BearSSL (TLS 1.2) dla programów na kartę i testu na PC.
 *
 * Gniazdo, czas i losowość daje platforma (siec.h): w radiu ladowarki.c (winsock przez modem TCU),
 * na PC test_tls.c. Certyfikaty główne: tls_ta.h (brssl ta, zobacz budowa.sh). Ważność certyfikatu
 * sprawdzana według zegara platformy; gdy zegar radia stoi w 2007 (bez łatki zegara), platforma
 * podaje datę katalogu stacji.
 * SPDX-License-Identifier: GPL-3.0-or-later (BearSSL: MIT, zobacz NOTICE.md) */
#include "bearssl.h"
#include "siec.h"
#include "tls_ta.h"

static br_ssl_client_context sc;
static br_x509_minimal_context xc;

/* Łańcuch w dowolnej kolejności: część serwerów (api.elo.city, cyber_Folks/Certum) wysyła certyfikat
 * główny przed pośrednim, a BearSSL (x509_minimal) wymaga kolejności liść -> wystawca -> ...
 * Ten moduł zbiera certyfikaty, układa je po DN wystawcy i podmiotu i dopiero wtedy podaje x509_minimal. */
#define KO_MAX 6
#define KO_BUF 12000
typedef struct { const br_x509_class *vt; unsigned char buf[KO_BUF]; unsigned dl, n, off[KO_MAX], len[KO_MAX]; int za_duzo; const char *nazwa; } kolejnosc_t;
static kolejnosc_t ko;
static int der_el(const unsigned char *p, unsigned n, unsigned *nag, unsigned *dl)   /* znacznik + długość */
{
    if (n < 2) return 0;
    unsigned l = p[1], h = 2;
    if (l & 0x80) { unsigned k = l & 0x7f; if (k > 3 || n < 2 + k) return 0; l = 0; for (unsigned i = 0; i < k; i++) l = (l << 8) | p[2 + i]; h = 2 + k; }
    if (h + l > n) return 0;
    *nag = h; *dl = l; return 1;
}
static int dn_cert(const unsigned char *c, unsigned n, const unsigned char **wyst, unsigned *wl, const unsigned char **podm, unsigned *pl)
{
    unsigned h, l;
    if (!der_el(c, n, &h, &l)) return 0;               /* Certificate */
    c += h; n = l;
    if (!der_el(c, n, &h, &l)) return 0;               /* tbsCertificate */
    c += h; n = l;
    const unsigned char *pola[7]; unsigned dl[7]; int k = 0;
    while (n && k < 7) { if (!der_el(c, n, &h, &l)) return 0; pola[k] = c; dl[k] = h + l; k++; c += h + l; n -= h + l; }
    int i = (k && pola[0][0] == 0xa0) ? 1 : 0;        /* [0] wersja */
    if (k < i + 5) return 0;
    *wyst = pola[i + 2]; *wl = dl[i + 2]; *podm = pola[i + 4]; *pl = dl[i + 4];
    return 1;
}
static void ko_start_chain(const br_x509_class **ctx, const char *nazwa) { ko.dl = ko.n = 0; ko.za_duzo = 0; ko.nazwa = nazwa; }
static void ko_start_cert(const br_x509_class **ctx, uint32_t len)
{
    if (ko.n >= KO_MAX || ko.dl + len > KO_BUF) { ko.za_duzo = 1; return; }
    ko.off[ko.n] = ko.dl; ko.len[ko.n] = 0;
}
static void ko_append(const br_x509_class **ctx, const unsigned char *b, size_t len)
{
    if (ko.za_duzo || ko.n >= KO_MAX || ko.dl + len > KO_BUF) { ko.za_duzo = 1; return; }
    for (size_t i = 0; i < len; i++) ko.buf[ko.dl + i] = b[i];
    ko.dl += len; ko.len[ko.n] += len;
}
static void ko_end_cert(const br_x509_class **ctx) { if (!ko.za_duzo && ko.n < KO_MAX) ko.n++; }
static int rowne(const unsigned char *a, unsigned al, const unsigned char *b, unsigned bl)
{ if (al != bl) return 0; for (unsigned i = 0; i < al; i++) if (a[i] != b[i]) return 0; return 1; }
static unsigned ko_end_chain(const br_x509_class **ctx)
{
    const br_x509_class **x = &xc.vtable;
    if (ko.za_duzo || !ko.n) return BR_ERR_X509_LIMIT_EXCEEDED;
    int kol[KO_MAX], uzyte[KO_MAX] = { 0 }, m = 0;
    kol[m++] = 0; uzyte[0] = 1;                       /* liść zawsze pierwszy */
    for (;;) {
        const unsigned char *w, *p; unsigned wl, pl;
        if (!dn_cert(ko.buf + ko.off[kol[m - 1]], ko.len[kol[m - 1]], &w, &wl, &p, &pl)) break;
        if (rowne(w, wl, p, pl)) break;               /* podpisany sam przez siebie: koniec */
        int nast = -1;
        for (unsigned j = 1; j < ko.n; j++) {
            const unsigned char *w2, *p2; unsigned wl2, pl2;
            if (uzyte[j] || !dn_cert(ko.buf + ko.off[j], ko.len[j], &w2, &wl2, &p2, &pl2)) continue;
            if (rowne(p2, pl2, w, wl)) { nast = j; break; }
        }
        if (nast < 0) break;
        kol[m++] = nast; uzyte[nast] = 1;
    }
    (*x)->start_chain(x, ko.nazwa);
    for (int i = 0; i < m; i++) {
        (*x)->start_cert(x, ko.len[kol[i]]);
        (*x)->append(x, ko.buf + ko.off[kol[i]], ko.len[kol[i]]);
        (*x)->end_cert(x);
    }
    return (*x)->end_chain(x);
}
static const br_x509_pkey *ko_get_pkey(const br_x509_class *const *ctx, unsigned *usages)
{ return xc.vtable->get_pkey(&xc.vtable, usages); }
static const br_x509_class KO_VT = { sizeof(kolejnosc_t), ko_start_chain, ko_start_cert, ko_append, ko_end_cert, ko_end_chain, ko_get_pkey };
static unsigned char iobuf[BR_SSL_BUFSIZE_BIDI];
static br_sslio_context ioc;
static int g_fd;
int tls_ostatni_blad;                 /* kod BearSSL (BR_ERR_*) ostatniego błędu TLS */

static int sock_read(void *ctx, unsigned char *buf, size_t len)
{
    int r = siec_odbierz(g_fd, buf, (int)len);
    return r > 0 ? r : -1;
}
static int sock_write(void *ctx, const unsigned char *buf, size_t len)
{
    int r = siec_wyslij(g_fd, buf, (int)len);
    return r > 0 ? r : -1;
}
static int dlug(const char *s) { int n = 0; while (s[n]) n++; return n; }
static int kopiuj(char *d, const char *s) { int n = 0; while (s[n]) { d[n] = s[n]; n++; } return n; }
static int male(int c) { return c >= 'A' && c <= 'Z' ? c + 32 : c; }
static int zaczyna(const char *s, const char *p)   /* bez rozróżniania wielkości liter */
{
    while (*p) { if (male(*s) != male(*p)) return 0; s++; p++; }
    return 1;
}

/* Kody: >= 0 długość treści w out (bez nagłówków, zakończona \0), *status = kod HTTP.
 * -1 DNS/połączenie, -2 TLS (szczegóły w tls_ostatni_blad), -3 odpowiedź nie HTTP, -4 za długa. */
int tls_get(const char *host, const char *sciezka, const char *naglowki, char *out, int max, int *status)
{
    static char req[1024];
    int n = kopiuj(req, "GET "); n += kopiuj(req + n, sciezka);
    n += kopiuj(req + n, " HTTP/1.1\r\nHost: "); n += kopiuj(req + n, host);
    n += kopiuj(req + n, "\r\nUser-Agent: leafmod-ladowarki/1\r\nAccept-Encoding: identity\r\nConnection: close\r\n");
    if (naglowki) n += kopiuj(req + n, naglowki);
    n += kopiuj(req + n, "\r\n");
    *status = 0; tls_ostatni_blad = 0;

    g_fd = siec_polacz(host, 443);
    if (g_fd < 0) return -1;
    siec_krok("TLS start");
    br_ssl_client_init_full(&sc, &xc, TAs, TAs_NUM);
    ko.vt = &KO_VT;
    br_ssl_engine_set_x509(&sc.eng, &ko.vt);
    br_ssl_engine_set_buffer(&sc.eng, iobuf, sizeof iobuf, 1);
    { unsigned char los[48]; siec_losowe(los, sizeof los); br_ssl_engine_inject_entropy(&sc.eng, los, sizeof los); }
    { unsigned dni, sek; siec_czas(&dni, &sek); br_x509_minimal_set_time(&xc, dni, sek); }
    br_ssl_client_reset(&sc, host, 0);
    br_sslio_init(&ioc, &sc.eng, sock_read, 0, sock_write, 0);
    if (br_sslio_write_all(&ioc, req, n) < 0 || br_sslio_flush(&ioc) < 0) {
        tls_ostatni_blad = br_ssl_engine_last_error(&sc.eng); siec_zamknij(g_fd); return -2;
    }
    siec_krok("TLS zapytanie wyslane");
    int tot = 0;
    for (;;) {
        if (tot >= max - 1) { siec_zamknij(g_fd); return -4; }
        int k = br_sslio_read(&ioc, out + tot, max - 1 - tot);
        if (k < 0) break;
        tot += k;
    }
    int err = br_ssl_engine_last_error(&sc.eng);
    siec_zamknij(g_fd);
    out[tot] = 0;
    if (err && !tot) { tls_ostatni_blad = err; return -2; }
    if (tot < 12 || !zaczyna(out, "HTTP/1.")) return -3;
    *status = (out[9] - '0') * 100 + (out[10] - '0') * 10 + (out[11] - '0');
    int body = -1, chunked = 0;
    for (int i = 0; i + 3 < tot; i++) {
        if (out[i] == '\n' && zaczyna(out + i + 1, "transfer-encoding:") ) {
            const char *p = out + i + 19; while (*p == ' ') p++;
            if (zaczyna(p, "chunked")) chunked = 1;
        }
        if (out[i] == '\r' && out[i + 1] == '\n' && out[i + 2] == '\r' && out[i + 3] == '\n') { body = i + 4; break; }
    }
    if (body < 0) return -3;
    int bl = 0;
    if (!chunked) {
        for (int i = body; i < tot; i++) out[bl++] = out[i];
    } else {                          /* rozmiar(hex)\r\n dane\r\n ... 0\r\n */
        int i = body;
        for (;;) {
            int sz = 0, any = 0;
            while (i < tot) { char c = out[i]; int d = c >= '0' && c <= '9' ? c - '0' : (male(c) >= 'a' && male(c) <= 'f') ? male(c) - 'a' + 10 : -1; if (d < 0) break; sz = sz * 16 + d; i++; any = 1; }
            while (i < tot && out[i] != '\n') i++;
            i++;
            if (!any || sz == 0 || i + sz > tot) break;
            for (int k = 0; k < sz; k++) out[bl++] = out[i + k];
            i += sz + 2;
        }
    }
    out[bl] = 0;
    (void)dlug;
    return bl;
}
