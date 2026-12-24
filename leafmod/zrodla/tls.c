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
    br_ssl_client_init_full(&sc, &xc, TAs, TAs_NUM);
    br_ssl_engine_set_buffer(&sc.eng, iobuf, sizeof iobuf, 1);
    { unsigned char los[48]; siec_losowe(los, sizeof los); br_ssl_engine_inject_entropy(&sc.eng, los, sizeof los); }
    { unsigned dni, sek; siec_czas(&dni, &sek); br_x509_minimal_set_time(&xc, dni, sek); }
    br_ssl_client_reset(&sc, host, 0);
    br_sslio_init(&ioc, &sc.eng, sock_read, 0, sock_write, 0);
    if (br_sslio_write_all(&ioc, req, n) < 0 || br_sslio_flush(&ioc) < 0) {
        tls_ostatni_blad = br_ssl_engine_last_error(&sc.eng); siec_zamknij(g_fd); return -2;
    }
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
