"""Protokół wysyłki logów z auta (wersja 1, „LL1”) – bez zależności od HA, testowalny osobno.

Ekran „Wyślij logi do HA” w radiu (wb_logi.dll) wysyła przez modem TCU pliki logów z karty
(WB_CAN.TXT, WBFAST.TXT, wba.log…) kawałkami, gołym HTTP jak alerty, tym samym kluczem 32 B:

  zapytanie:  POST <ścieżka>?v=1&n=<nonce 24 hex>&f=<plik>&g=<generacja>&o=<offset>&r=<bajtów>&c=<0|1>
              ciało = szyfrogram || tag(16): ChaCha20-Poly1305(klucz, nonce=n, kawałek,
                      aad=b"LL1q|" + n_hex + b"|" + f + b"|" + g + b"|" + o + b"|" + r + b"|" + c)
              c=1: kawałek skompresowany LZ4 (format blokowy), r = długość przed kompresją;
              r=0 i puste dane: tylko pytanie o stan („ile już masz?”).
              f = nazwa pliku na karcie, g = generacja (auto zwiększa ją, gdy plik na karcie zrobił się
              krótszy niż wysłane – np. program obciął swój log), o = offset kawałka w tej generacji.
  odpowiedź:  200 application/octet-stream: nonce_serwera(12) || szyfrogram || tag(16)
              AEAD(klucz, nonce_serwera, b"OK <bajtów w tej generacji>\\n", aad=b"LL1r|" + nonce_auta)
              Auto wysyła dalej od tej liczby: serwer, który czegoś nie ma, prosi o to jeszcze raz,
              a to, co już ma, jest pomijane. Dzięki temu przerwana wysyłka wznawia się sama.

W HA pliki leżą w <config>/leafmod/logi/<plik> – kolejne generacje doklejone na końcu.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass

from cryptography.hazmat.primitives.ciphers.aead import ChaCha20Poly1305

WERSJA = "1"
NAZWA_RE = re.compile(r"^[A-Za-z0-9_.-]{1,24}$")
MAKS_KAWALEK = 64 * 1024        # bajtów przed kompresją


@dataclass
class Kawalek:
    nonce: bytes
    plik: str
    gen: int
    offset: int
    dane: bytes                 # po rozpakowaniu; b"" = pytanie o stan


def lz4_rozpakuj(src: bytes, dlugosc: int) -> bytes:
    """Blok LZ4 (bez ramki) -> dane o długości `dlugosc`; ValueError przy błędzie."""
    out = bytearray()
    i, n = 0, len(src)
    while i < n:
        t = src[i]; i += 1
        lit = t >> 4
        if lit == 15:
            while True:
                if i >= n:
                    raise ValueError("lz4: urwana długość literałów")
                b = src[i]; i += 1; lit += b
                if b != 255:
                    break
        if i + lit > n:
            raise ValueError("lz4: urwane literały")
        out += src[i:i + lit]; i += lit
        if i >= n:
            break                                   # ostatnia sekwencja: same literały
        if i + 2 > n:
            raise ValueError("lz4: urwany offset")
        off = src[i] | (src[i + 1] << 8); i += 2
        if off == 0 or off > len(out):
            raise ValueError("lz4: zły offset")
        ml = (t & 15) + 4
        if (t & 15) == 15:
            while True:
                if i >= n:
                    raise ValueError("lz4: urwana długość dopasowania")
                b = src[i]; i += 1; ml += b
                if b != 255:
                    break
        if len(out) + ml > dlugosc:
            raise ValueError("lz4: za długie")
        s = len(out) - off
        for k in range(ml):                         # nakładanie się (off < ml) jest dozwolone
            out.append(out[s + k])
    if len(out) != dlugosc:
        raise ValueError("lz4: zła długość %d != %d" % (len(out), dlugosc))
    return bytes(out)


def lz4_spakuj(data: bytes) -> bytes:
    """Prosty kompresor zgodny z wb_logi.dll (testy i narzędzia; nie musi być identyczny)."""
    n = len(data)
    out = bytearray()
    tab: dict[bytes, int] = {}
    i = anchor = 0
    lim = n - 12
    def dl(x):
        while x >= 255:
            out.append(255); x -= 255
        out.append(x)
    while i < lim:
        k = data[i:i + 4]
        j = tab.get(k)
        tab[k] = i
        if j is None or i - j > 65535:
            i += 1
            continue
        ml = 4
        while i + ml < n - 5 and data[j + ml] == data[i + ml]:
            ml += 1
        lit = i - anchor
        out.append((min(lit, 15) << 4) | min(ml - 4, 15))
        if lit >= 15:
            dl(lit - 15)
        out += data[anchor:i]
        out += (i - j).to_bytes(2, "little")
        if ml - 4 >= 15:
            dl(ml - 4 - 15)
        i += ml
        anchor = i
    lit = n - anchor
    out.append(min(lit, 15) << 4)
    if lit >= 15:
        dl(lit - 15)
    out += data[anchor:]
    return bytes(out)


def _aad(n_hex: str, q: dict) -> bytes:
    return ("LL1q|%s|%s|%s|%s|%s|%s" % (n_hex, q["f"], q["g"], q["o"], q["r"], q["c"])).encode()


def sprawdz(klucz: bytes, q: dict, cialo: bytes) -> Kawalek | None:
    """None = nieprawidłowe (wersja, format, tag, rozpakowanie)."""
    try:
        if q.get("v") != WERSJA:
            return None
        n_hex = q.get("n", "")
        n = bytes.fromhex(n_hex)
        f, g, o, r, c = q.get("f", ""), q.get("g", ""), q.get("o", ""), q.get("r", ""), q.get("c", "0")
        if len(n) != 12 or not NAZWA_RE.match(f) or not (g.isdigit() and o.isdigit() and r.isdigit()) or c not in ("0", "1"):
            return None
        r_i = int(r)
        if r_i > MAKS_KAWALEK or len(cialo) < 16 or len(cialo) > MAKS_KAWALEK + 1024 + 16:
            return None
        plain = ChaCha20Poly1305(klucz).decrypt(n, cialo, _aad(n_hex, {"f": f, "g": g, "o": o, "r": r, "c": c}))
        dane = lz4_rozpakuj(plain, r_i) if c == "1" else plain
        if len(dane) != r_i:
            return None
        return Kawalek(n, f, int(g), int(o), dane)
    except Exception:          # zły hex, zły tag, złe LZ4 – wszystko to samo: nie wpuszczamy
        return None


def odpowiedz(klucz: bytes, k: Kawalek, ile: int) -> bytes:
    ns = os.urandom(12)
    return ns + ChaCha20Poly1305(klucz).encrypt(ns, b"OK %d\n" % ile, b"LL1r|" + k.nonce)


def zapytanie(klucz: bytes, nonce: bytes, plik: str, gen: int, offset: int, dane: bytes, kompresja=True):
    """Strona auta (do testów): -> (parametry zapytania, ciało)."""
    c = "1" if kompresja and dane else "0"
    q = {"v": WERSJA, "n": nonce.hex(), "f": plik, "g": str(gen), "o": str(offset), "r": str(len(dane)), "c": c}
    plain = lz4_spakuj(dane) if c == "1" else dane
    return q, ChaCha20Poly1305(klucz).encrypt(nonce, plain, _aad(q["n"], q))
