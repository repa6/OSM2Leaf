/* test_tls.c - ten sam kod TLS co w radiu (tls.c + BearSSL), uruchamiany na PC (Linux/WSL).
 * Sprawdza certyfikaty główne, szyfry i zapytania ekranu ładowarek:
 *   ./test_tls                       EIPA nearest + Elocity (klucz API z portalu, nie wypisywany)
 *   ./test_tls HOST SCIEZKA          dowolne zapytanie
 * Budowa: zobacz budowa.sh (cc -I bearssl/inc ...). */
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
#include <time.h>
#include <unistd.h>
#include <netdb.h>
#include <sys/socket.h>
#include <sys/time.h>
#include "siec.h"

int siec_polacz(const char *host, int port)
{
    struct addrinfo h = { 0 }, *r; char ps[8]; snprintf(ps, sizeof ps, "%d", port);
    h.ai_socktype = SOCK_STREAM;
    if (getaddrinfo(host, ps, &h, &r)) return -1;
    int fd = socket(r->ai_family, SOCK_STREAM, 0);
    if (fd < 0 || connect(fd, r->ai_addr, r->ai_addrlen)) { freeaddrinfo(r); return -1; }
    freeaddrinfo(r);
    struct timeval tv = { 20, 0 }; setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof tv);
    return fd;
}
int siec_wyslij(int fd, const void *b, int n) { return (int)write(fd, b, n); }
int siec_odbierz(int fd, void *b, int n) { return (int)read(fd, b, n); }
void siec_zamknij(int fd) { close(fd); }
void siec_czas(unsigned *dni, unsigned *sek)
{
    time_t t = time(0);
    *dni = (unsigned)(t / 86400) + 719528; *sek = (unsigned)(t % 86400);
}
void siec_losowe(unsigned char *b, int n) { FILE *f = fopen("/dev/urandom", "rb"); if (!f || fread(b, 1, n, f) != (size_t)n) exit(9); fclose(f); }

static char buf[2 * 1024 * 1024];
static double teraz(void) { struct timeval t; gettimeofday(&t, 0); return t.tv_sec + t.tv_usec / 1e6; }
static int jedno(const char *host, const char *path, const char *hdr)
{
    int st; double t = teraz();
    int n = tls_get(host, path, hdr, buf, sizeof buf, &st);
    printf("%s%s -> wynik %d, HTTP %d, %.2f s", host, path, n, st, teraz() - t);
    if (n < 0) printf(", blad TLS %d", tls_ostatni_blad);
    printf("\n");
    if (n > 0) { printf("  %.200s\n", buf); }
    return n;
}
int main(int argc, char **argv)
{
    if (argc == 3) return jedno(argv[1], argv[2], 0) < 0;
    jedno("eipa.udt.gov.pl", "/ajax/nearest/50.1210/19.7226/20", "X-Requested-With: XMLHttpRequest\r\nAccept: application/json\r\n");
    jedno("eipa.udt.gov.pl", "/ajax/pool_html/240", "X-Requested-With: XMLHttpRequest\r\nAccept: application/json\r\n");
    /* klucz Elocity: z portalu, jak w kreatorze; nie wypisujemy go */
    if (jedno("zaplac.elo.city", "/", 0) <= 0) return 1;
    char *js = strstr(buf, "/assets/index-"); if (!js) { printf("brak skryptu portalu\n"); return 1; }
    char p[128]; int k = 0; while (js[k] && js[k] != '"' && k < 120) { p[k] = js[k]; k++; } p[k] = 0;
    int st, n = tls_get("zaplac.elo.city", p, 0, buf, sizeof buf, &st);
    printf("skrypt portalu: %d B, HTTP %d\n", n, st);
    char *a = strstr(buf, "API_KEY:\""); if (!a) { printf("brak klucza\n"); return 1; }
    a += 9; char key[128]; k = 0; while (a[k] != '"' && k < 120) { key[k] = a[k]; k++; } key[k] = 0;
    char hdr[256]; snprintf(hdr, sizeof hdr, "Api-Key: %s\r\nAccept: application/json\r\n", key);
    memset(key, 0, sizeof key);
    jedno("api.elo.city", "/ad-hoc/chargers?fromLat=50.0300&fromLng=19.5800&toLat=50.2100&toLng=19.8600", hdr);
    jedno("api.elo.city", "/ad-hoc/location/49.782913648714/19.025460718281", hdr);
    memset(hdr, 0, sizeof hdr);
    return 0;
}
