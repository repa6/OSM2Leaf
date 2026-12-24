/* siec.h - to, czego tls.c potrzebuje od platformy (radio: ladowarki.c, PC: test_tls.c). */
int siec_polacz(const char *host, int port);            /* gniazdo TCP albo < 0 */
int siec_wyslij(int fd, const void *buf, int len);       /* > 0 wysłane bajty */
int siec_odbierz(int fd, void *buf, int len);            /* > 0 odebrane, <= 0 koniec/błąd */
void siec_zamknij(int fd);
void siec_czas(unsigned *dni, unsigned *sekundy);        /* dni od 1 stycznia roku 0, sekundy dnia (UTC) */
void siec_losowe(unsigned char *buf, int len);
void siec_krok(const char *opis);                       /* do logu: etap zapytania */

int tls_get(const char *host, const char *sciezka, const char *naglowki, char *out, int max, int *status);
extern int tls_ostatni_blad;
