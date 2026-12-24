#!/usr/bin/env python3
"""card_unlock.py - łatka Navi.exe (X210ECNI.181, obraz A na karcie, obie kopie).

Przerabia pozycję menu Ustawienia > Inne > "Initialisation of Map SD Memory Card"
tak, by zamiast formatować kartę w slocie A, ZDJĘŁA HASŁO CMD42 z karty mapy w
slocie B (tej, na której działa radio) - używając hasła zapisanego w jednostce
(PROD+0x100). Dzięki temu kartę zablokowaną do auta można odblokować z menu,
bez wyjmowania i bez PC. Karta mapy nie jest kasowana - zmieniane jest tylko hasło.

Port z OSM2Leaf ze0_mapcard_unlock.py (cel .158) na nasz .181. Każdy bajt
zweryfikowany wprost w obrazie; string DSK8: ma w .181 dokładnie 5 odwołań i
wszystkie należą do tej jednej funkcji (wątek montowania karty używa innego).

Cztery zmiany w każdej z dwóch kopii obrazu A:
  1. L"DSK8:" (VA 0x1cec58) -> L"DSK1:"  : operuj na karcie mapy (slot B), nie A.
  2. 0x4bf1be jsr @r3 (sprawdzenie karty slotu A) -> mov #0,r0 : "karta OK" bez dotykania karty.
  3. 0x4ddd5a tst r2,r2 (flaga z tego sprawdzenia) -> clrt.
  4. 0x4ddd6e 10d3 0b43 -> bra 0x4ddd94; nop : po CLR_PWD pomiń zerowanie i format.

Wyłącznie karta; pamięć wewnętrzna radia nietknięta. Powrót: ta sama karta z
oryginalnym (niełatanym) obrazem, albo --undo.

  card_unlock.py OBRAZ [--check] [--undo]
"""
import argparse
import array
import struct
import sys

COPIES = (0x200000, 0x2000000)
OBASE = 0xa85200   # offset-w-ciele = VA + OBASE (to samo dla .text i stringa, obie kopie)

# (VA, fabrycznie, po łatce, opis)
EDITS = [
    (0x001cec58, "DSK8:\0".encode("utf-16le"), "DSK1:\0".encode("utf-16le"),
     "urządzenie DSK8: -> DSK1: (karta mapy, slot B)"),
    (0x004bf1be, bytes.fromhex("0b43"), bytes.fromhex("00e0"),
     "pomiń sprawdzenie karty slotu A (jsr -> mov #0,r0)"),
    (0x004ddd5a, bytes.fromhex("2822"), bytes.fromhex("0800"),
     "zignoruj flagę slotu A (tst -> clrt)"),
    (0x004ddd6e, bytes.fromhex("10d30b43"), bytes.fromhex("11a00900"),
     "pomiń zerowanie i format (bra 0x4ddd94; nop)"),
]


# --veup (tylko X210ECNI.181): zamiast samego pominięcia formatu ładuje \SystemSD\wbveup.dll, który
# ustawia żądanie aktualizacji (rekord VEUP), więc po włożeniu karty z powrotem radio uruchamia
# samoblokadę (wblock.exe z obrazu B) i karta sama się blokuje. Ścieżkę DLL trzymamy w końcówce
# strony .text Navi.exe za vsize (0x55d40a; strona mapowana, kod jej nie używa).
VEUP_FMT_VA = 0x004ddd6e
VEUP_FMT_FAB = bytes.fromhex("10d30b4309000820f2890ed80fd30b4382640820ec89")
VEUP_FMT_OLD = bytes.fromhex("11a00900") + VEUP_FMT_FAB[4:]          # stara łatka 4 (bez VEUP)
VEUP_STR_VA = 0x0055d500
VEUP_LL_STUB = 0x0053ac34                                           # import LoadLibraryW w Navi.exe
VEUP_FMT_NEW = (bytes.fromhex("03d4"      # mov.l @(0x4ddd7c),r4 : ścieżka DLL
                              "03d3"      # mov.l @(0x4ddd80),r3 : LoadLibraryW
                              "0b43"      # jsr @r3
                              "0900"      # nop
                              "0da0"      # bra 0x4ddd94 (wynik jak po samym CLR_PWD)
                              "01e0"      # mov #1,r0 (CLR_PWD się udał, inaczej nie byłoby nas tu)
                              "0900")     # wyrównanie
                + struct.pack("<II", VEUP_STR_VA, VEUP_LL_STUB))
VEUP_STR = "\\SystemSD\\wbveup.dll\0".encode("utf-16le")
VEUP_STR_FAB = bytes.fromhex("d9db530cf352e163896f8009eb5618521eb0d01c358ae802a7d9fca48039aca4d840fceeab5b017e5012")
ALT = {}                                                            # VA -> inne dopuszczalne "fabryczne"


def wlacz_veup():
    global EDITS
    if [e[0] for e in EDITS] != [0x001cec58, 0x004bf1be, 0x004ddd5a, 0x004ddd6e] or OBASE != 0xa85200:
        sys.exit("--veup: tylko X210ECNI.181 (adresy tej karty są inne)")
    EDITS = EDITS[:3] + [
        (VEUP_FMT_VA, VEUP_FMT_FAB, VEUP_FMT_NEW, "po CLR_PWD: LoadLibraryW(wbveup.dll), bez formatu"),
        (VEUP_STR_VA, VEUP_STR_FAB, VEUP_STR, "ścieżka \\SystemSD\\wbveup.dll (koniec strony .text)"),
    ]
    ALT[VEUP_FMT_VA] = VEUP_FMT_OLD


def ustaw(A):
    """Adresy z adresy.py (JSON z karty źródłowej) zamiast stałych X210ECNI.181."""
    global OBASE, EDITS
    u = A.get('unlock')
    if not u:
        sys.exit('odblokowanie z menu: na tej karcie nie znaleziono miejsc łatki')
    OBASE = u['obase']
    nowe = [u['dsk'], u['chk'] + 0x10, u['tst'] + 0x10, u['fmt'] + 0x10]
    EDITS = [(va, fab, new, opis) for va, (_, fab, new, opis) in zip(nowe, EDITS)]


def sum4(body):
    ln = struct.unpack_from("<I", body, 0)[0]
    w = array.array("I")
    w.frombytes(bytes(body[0x200:0x200 + ln]))
    return sum(w) & 0xFFFFFFFF


def stan(body, undo=False):
    """Zwraca listę (VA, opis, 'fabryka'/'po łatce'/'nieznane') dla jednej kopii."""
    out = []
    for va, fab, new, opis in EDITS:
        o = va + OBASE
        cur = bytes(body[o:o + len(fab)])
        if cur == ALT.get(va):
            cur = fab
        s = "fabryka" if cur == fab else "po łatce" if cur == new else "nieznane"
        out.append((va, opis, s))
    return out


def przetworz(path, check=False, undo=False):
    tryb = "rb" if check else "r+b"
    zmian_total = 0
    with open(path, tryb) as f:
        for base in COPIES:
            f.seek(base)
            ln = struct.unpack("<I", f.read(4))[0]
            f.seek(base)
            body = bytearray(f.read(0x200 + ln))
            if body[0x30:0x34] != b"SUM4":
                sys.exit("brak nagłówka SUM4 pod 0x%x - to nie obraz A .181?" % base)
            zmian = 0
            for va, fab, new, opis in EDITS:
                o = va + OBASE
                cur = bytes(body[o:o + len(fab)])
                want_from, want_to = (new, fab) if undo else (fab, new)
                if cur == ALT.get(va):
                    cur = fab
                if cur not in (fab, new):
                    sys.exit("0x%x VA 0x%08x: nieoczekiwane bajty %s (fabryka %s) - inna wersja?"
                             % (base, va, cur.hex(), fab.hex()))
                if cur == want_from and fab != new and not check:
                    body[o:o + len(fab)] = want_to
                    zmian += 1
            st = stan(body, undo)
            znak = "✓" if all(s == ("fabryka" if undo else "po łatce") for _, _, s in st) else "·"
            print("0x%x: %s %s" % (base, znak,
                  "sprawdzenie" if check else "%d zmian" % zmian))
            for va, opis, s in st:
                print("        VA 0x%08x  %-10s  %s" % (va, s, opis))
            if zmian:
                struct.pack_into("<I", body, 0x34, sum4(body))
                f.seek(base)
                f.write(body)
                zmian_total += zmian
    return zmian_total


def selftest():
    """Syntetyczny obraz: nagłówek SUM4 + ciało z bajtami fabrycznymi w miejscach EDITS."""
    import os
    import tempfile
    size = COPIES[1] + 0x1000000
    # minimalny spójny obraz: dla każdej kopii nagłówek z ln i SUM4, bajty fabryczne
    maxoff = max(va + OBASE + len(fab) for va, fab, _, _ in EDITS)
    ln = (maxoff + 0x1000) & ~3
    buf = bytearray(COPIES[1] + ln + 0x1000)
    for base in COPIES:
        struct.pack_into("<I", buf, base, ln)
        buf[base + 0x30:base + 0x34] = b"SUM4"
        for va, fab, _, _ in EDITS:
            o = base + va + OBASE
            buf[o:o + len(fab)] = fab
        struct.pack_into("<I", buf, base + 0x34, sum4(buf[base:base + 0x200 + ln]))
    fd, p = tempfile.mkstemp(suffix=".img")
    os.write(fd, buf)
    os.close(fd)
    try:
        assert przetworz(p, check=True) == 0
        assert przetworz(p) == len(EDITS) * len(COPIES)
        assert przetworz(p) == 0, "druga łatka nie powinna nic zmienić"
        # SUM4 spójny po łatce
        with open(p, "rb") as f:
            for base in COPIES:
                f.seek(base)
                lnn = struct.unpack("<I", f.read(4))[0]
                f.seek(base)
                b = f.read(0x200 + lnn)
                assert struct.unpack_from("<I", b, 0x34)[0] == sum4(b), "SUM4 rozjazd 0x%x" % base
        assert przetworz(p, undo=True) == len(EDITS) * len(COPIES)
        assert przetworz(p, check=True) == 0
        print("selftest OK")
    finally:
        os.unlink(p)


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("image", nargs="?")
    ap.add_argument("--check", action="store_true", help="tylko pokaż stan, nie zapisuj")
    ap.add_argument("--undo", action="store_true", help="przywróć bajty fabryczne")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--veup", action="store_true",
                    help="po odblokowaniu ustaw tryb aktualizacji (samoblokada po włożeniu karty; tylko .181)")
    ap.add_argument("--adresy", help="JSON z adresy.py (karta źródłowa); bez tego stałe X210ECNI.181")
    a = ap.parse_args()
    if a.adresy:
        import json
        ustaw(json.load(open(a.adresy)))
    if a.veup:
        wlacz_veup()
    if a.selftest:
        return selftest()
    if not a.image:
        ap.error("podaj obraz albo --selftest")
    przetworz(a.image, check=a.check, undo=a.undo)


if __name__ == "__main__":
    main()
