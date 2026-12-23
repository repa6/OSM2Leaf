/* aead.h - ChaCha20-Poly1305 (RFC 8439) bez biblioteki C, dla DLL-i leafmod (SH-4, little endian).
 * Poly1305: wariant 32-bitowy (26-bitowe limby, jak poly1305-donna-32). Tylko to, czego trzeba
 * alertom: aead_seal / aead_open na jednym buforze. Klucz 32 B, nonce 12 B, tag 16 B.
 * Uwaga: nonce nie może się powtórzyć dla tego samego klucza (alerty: licznik rozruchów + tick + numer). */
#ifndef AEAD_H
#define AEAD_H
typedef unsigned int a_u32;
typedef unsigned long long a_u64;

static a_u32 a_ld32(const unsigned char *p) { return p[0] | (p[1] << 8) | (p[2] << 16) | ((a_u32)p[3] << 24); }
static void a_st32(unsigned char *p, a_u32 v) { p[0] = v; p[1] = v >> 8; p[2] = v >> 16; p[3] = v >> 24; }
#define A_ROTL(v, n) (((v) << (n)) | ((v) >> (32 - (n))))
#define A_QR(a, b, c, d) a += b; d ^= a; d = A_ROTL(d, 16); c += d; b ^= c; b = A_ROTL(b, 12); \
                         a += b; d ^= a; d = A_ROTL(d, 8);  c += d; b ^= c; b = A_ROTL(b, 7)

static void chacha_block(const unsigned char key[32], a_u32 ctr, const unsigned char nonce[12], unsigned char out[64])
{
    a_u32 s[16], x[16];
    s[0] = 0x61707865; s[1] = 0x3320646e; s[2] = 0x79622d32; s[3] = 0x6b206574;
    for (int i = 0; i < 8; i++) s[4 + i] = a_ld32(key + 4 * i);
    s[12] = ctr; s[13] = a_ld32(nonce); s[14] = a_ld32(nonce + 4); s[15] = a_ld32(nonce + 8);
    for (int i = 0; i < 16; i++) x[i] = s[i];
    for (int i = 0; i < 10; i++) {
        A_QR(x[0], x[4], x[8], x[12]); A_QR(x[1], x[5], x[9], x[13]); A_QR(x[2], x[6], x[10], x[14]); A_QR(x[3], x[7], x[11], x[15]);
        A_QR(x[0], x[5], x[10], x[15]); A_QR(x[1], x[6], x[11], x[12]); A_QR(x[2], x[7], x[8], x[13]); A_QR(x[3], x[4], x[9], x[14]);
    }
    for (int i = 0; i < 16; i++) a_st32(out + 4 * i, x[i] + s[i]);
}
static void chacha_xor(const unsigned char key[32], a_u32 ctr, const unsigned char nonce[12], unsigned char *buf, int n)
{
    unsigned char ks[64];
    for (int off = 0; off < n; off += 64, ctr++) {
        chacha_block(key, ctr, nonce, ks);
        for (int i = 0; i < 64 && off + i < n; i++) buf[off + i] ^= ks[i];
    }
}

/* ---- Poly1305 ---- */
typedef struct { a_u32 r[5], h[5], pad[4]; unsigned char buf[16]; int left; } a_poly;
static void poly_init(a_poly *st, const unsigned char key[32])
{
    st->r[0] = (a_ld32(key + 0)) & 0x3ffffff;
    st->r[1] = (a_ld32(key + 3) >> 2) & 0x3ffff03;
    st->r[2] = (a_ld32(key + 6) >> 4) & 0x3ffc0ff;
    st->r[3] = (a_ld32(key + 9) >> 6) & 0x3f03fff;
    st->r[4] = (a_ld32(key + 12) >> 8) & 0x00fffff;
    for (int i = 0; i < 5; i++) st->h[i] = 0;
    for (int i = 0; i < 4; i++) st->pad[i] = a_ld32(key + 16 + 4 * i);
    st->left = 0;
}
static void poly_blocks(a_poly *st, const unsigned char *m, int n, a_u32 hibit)
{
    a_u32 r0 = st->r[0], r1 = st->r[1], r2 = st->r[2], r3 = st->r[3], r4 = st->r[4];
    a_u32 s1 = r1 * 5, s2 = r2 * 5, s3 = r3 * 5, s4 = r4 * 5;
    a_u32 h0 = st->h[0], h1 = st->h[1], h2 = st->h[2], h3 = st->h[3], h4 = st->h[4];
    while (n >= 16) {
        h0 += (a_ld32(m + 0)) & 0x3ffffff;
        h1 += (a_ld32(m + 3) >> 2) & 0x3ffffff;
        h2 += (a_ld32(m + 6) >> 4) & 0x3ffffff;
        h3 += (a_ld32(m + 9) >> 6) & 0x3ffffff;
        h4 += (a_ld32(m + 12) >> 8) | hibit;
        a_u64 d0 = (a_u64)h0 * r0 + (a_u64)h1 * s4 + (a_u64)h2 * s3 + (a_u64)h3 * s2 + (a_u64)h4 * s1;
        a_u64 d1 = (a_u64)h0 * r1 + (a_u64)h1 * r0 + (a_u64)h2 * s4 + (a_u64)h3 * s3 + (a_u64)h4 * s2;
        a_u64 d2 = (a_u64)h0 * r2 + (a_u64)h1 * r1 + (a_u64)h2 * r0 + (a_u64)h3 * s4 + (a_u64)h4 * s3;
        a_u64 d3 = (a_u64)h0 * r3 + (a_u64)h1 * r2 + (a_u64)h2 * r1 + (a_u64)h3 * r0 + (a_u64)h4 * s4;
        a_u64 d4 = (a_u64)h0 * r4 + (a_u64)h1 * r3 + (a_u64)h2 * r2 + (a_u64)h3 * r1 + (a_u64)h4 * r0;
        a_u32 c;
        c = (a_u32)(d0 >> 26); h0 = (a_u32)d0 & 0x3ffffff;
        d1 += c; c = (a_u32)(d1 >> 26); h1 = (a_u32)d1 & 0x3ffffff;
        d2 += c; c = (a_u32)(d2 >> 26); h2 = (a_u32)d2 & 0x3ffffff;
        d3 += c; c = (a_u32)(d3 >> 26); h3 = (a_u32)d3 & 0x3ffffff;
        d4 += c; c = (a_u32)(d4 >> 26); h4 = (a_u32)d4 & 0x3ffffff;
        h0 += c * 5; c = h0 >> 26; h0 &= 0x3ffffff; h1 += c;
        m += 16; n -= 16;
    }
    st->h[0] = h0; st->h[1] = h1; st->h[2] = h2; st->h[3] = h3; st->h[4] = h4;
}
static void poly_update(a_poly *st, const unsigned char *m, int n)
{
    if (st->left) {
        int want = 16 - st->left; if (want > n) want = n;
        for (int i = 0; i < want; i++) st->buf[st->left + i] = m[i];
        n -= want; m += want; st->left += want;
        if (st->left < 16) return;
        poly_blocks(st, st->buf, 16, 1u << 24); st->left = 0;
    }
    if (n >= 16) { int w = n & ~15; poly_blocks(st, m, w, 1u << 24); m += w; n -= w; }
    for (int i = 0; i < n; i++) st->buf[st->left + i] = m[i];
    st->left += n;
}
static void poly_finish(a_poly *st, unsigned char mac[16])
{
    if (st->left) {
        int i = st->left; st->buf[i++] = 1; for (; i < 16; i++) st->buf[i] = 0;
        poly_blocks(st, st->buf, 16, 0);
    }
    a_u32 h0 = st->h[0], h1 = st->h[1], h2 = st->h[2], h3 = st->h[3], h4 = st->h[4], c;
    c = h1 >> 26; h1 &= 0x3ffffff; h2 += c; c = h2 >> 26; h2 &= 0x3ffffff; h3 += c; c = h3 >> 26; h3 &= 0x3ffffff;
    h4 += c; c = h4 >> 26; h4 &= 0x3ffffff; h0 += c * 5; c = h0 >> 26; h0 &= 0x3ffffff; h1 += c;
    a_u32 g0 = h0 + 5; c = g0 >> 26; g0 &= 0x3ffffff;
    a_u32 g1 = h1 + c; c = g1 >> 26; g1 &= 0x3ffffff;
    a_u32 g2 = h2 + c; c = g2 >> 26; g2 &= 0x3ffffff;
    a_u32 g3 = h3 + c; c = g3 >> 26; g3 &= 0x3ffffff;
    a_u32 g4 = h4 + c - (1u << 26);
    a_u32 mask = (g4 >> 31) - 1;            /* g4 < 0 (h < p) -> mask 0 -> zostaw h */
    g0 &= mask; g1 &= mask; g2 &= mask; g3 &= mask; g4 &= mask; mask = ~mask;
    h0 = (h0 & mask) | g0; h1 = (h1 & mask) | g1; h2 = (h2 & mask) | g2; h3 = (h3 & mask) | g3; h4 = (h4 & mask) | g4;
    h0 = (h0) | (h1 << 26); h1 = (h1 >> 6) | (h2 << 20); h2 = (h2 >> 12) | (h3 << 14); h3 = (h3 >> 18) | (h4 << 8);
    a_u64 f;
    f = (a_u64)h0 + st->pad[0]; h0 = (a_u32)f;
    f = (a_u64)h1 + st->pad[1] + (f >> 32); h1 = (a_u32)f;
    f = (a_u64)h2 + st->pad[2] + (f >> 32); h2 = (a_u32)f;
    f = (a_u64)h3 + st->pad[3] + (f >> 32); h3 = (a_u32)f;
    a_st32(mac, h0); a_st32(mac + 4, h1); a_st32(mac + 8, h2); a_st32(mac + 12, h3);
}
static void aead_mac(const unsigned char key[32], const unsigned char nonce[12], const unsigned char *aad, int an,
                     const unsigned char *ct, int cn, unsigned char tag[16])
{
    unsigned char pk[64], z[16] = { 0 }, len[16];
    chacha_block(key, 0, nonce, pk);
    a_poly st; poly_init(&st, pk);
    poly_update(&st, aad, an); if (an & 15) poly_update(&st, z, 16 - (an & 15));
    poly_update(&st, ct, cn); if (cn & 15) poly_update(&st, z, 16 - (cn & 15));
    for (int i = 0; i < 16; i++) len[i] = 0;
    a_st32(len, an); a_st32(len + 8, cn);
    poly_update(&st, len, 16);
    poly_finish(&st, tag);
    for (int i = 0; i < 64; i++) pk[i] = 0;
}
/* szyfruje buf[0..n) w miejscu, tag do tag[16] */
static void aead_seal(const unsigned char key[32], const unsigned char nonce[12], const unsigned char *aad, int an,
                      unsigned char *buf, int n, unsigned char tag[16])
{
    chacha_xor(key, 1, nonce, buf, n);
    aead_mac(key, nonce, aad, an, buf, n, tag);
}
/* 1 = tag się zgadza, buf odszyfrowany w miejscu; 0 = zły tag, buf nietknięty */
static int aead_open(const unsigned char key[32], const unsigned char nonce[12], const unsigned char *aad, int an,
                     unsigned char *buf, int n, const unsigned char tag[16])
{
    unsigned char t[16]; aead_mac(key, nonce, aad, an, buf, n, t);
    unsigned d = 0; for (int i = 0; i < 16; i++) d |= t[i] ^ tag[i];
    if (d) return 0;
    chacha_xor(key, 1, nonce, buf, n);
    return 1;
}
#endif
