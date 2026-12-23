#!/usr/bin/env python3
"""bt_bvra.py - łatka BT_MGR.dll (X210ECNI.181, obraz A na karcie, obie kopie) dla asystenta głosowego.

BT_MGR wysyła do modułu BT komendy AT HFP przez HOST_HFP_CUSTOM_CMD_REQ (0x59); tekst składa funkcja
0x036799f4 znak po znaku (mov #znak,r0). Pozycja 21 (IOCTL 0x801920e4 = sendCustomCmd z numerem 1)
daje "AT+CIND=?\\r". Łatka zmienia 5 stałych tak, że ta pozycja wysyła "AT+BVRA=1\\r" (ta sama długość):
telefon uruchamia asystenta (Siri / Google). Wyłącznie karta; pamięć wewnętrzna nietknięta.

  bt_bvra.py OBRAZ [--check] [--undo]
"""
import argparse, struct, sys, array

COPIES = (0x200000, 0x2000000)
DELTA = {0x200000: 0, 0x2000000: 0x1e00000}
# VA -> offset na karcie w pierwszej kopii (cerom.py va2file): 0x03679a88 -> 0x006edc88
VA0, OFF0 = 0x03679a88, 0x006edc88
EDITS = [  # (VA, fabrycznie, po łatce)  'mov #imm,r0' = e0 imm (little endian: imm, e0)
    (0x03679a84, 0x2b, 0x2b),   # '+'  (tylko kontrola)
    (0x03679a88, 0x43, 0x42),   # 'C' -> 'B'
    (0x03679a8c, 0x49, 0x56),   # 'I' -> 'V'
    (0x03679a90, 0x4e, 0x52),   # 'N' -> 'R'
    (0x03679a94, 0x44, 0x41),   # 'D' -> 'A'
    (0x03679a98, 0x3d, 0x3d),   # '='  (tylko kontrola)
    (0x03679a9e, 0x3f, 0x31),   # '?' -> '1'
]

OKNO181 = 0x03679a64        # początek wzorca 'bvra' w adresy.py (.181)

def ustaw(A):
    """Adresy z adresy.py (JSON z karty źródłowej) zamiast stałych X210ECNI.181."""
    global VA0, OFF0, EDITS
    if not A.get('BVRA_VA0'):
        sys.exit('łatka BT_MGR: na tej karcie nie znaleziono miejsca łatki')
    d = A['BVRA_VA0'] - OKNO181
    VA0, OFF0 = A['BVRA_VA0'], A['BVRA_OFF']
    EDITS = [(va + d, fab, nowy) for va, fab, nowy in EDITS]

def off(va, base):
    return OFF0 + DELTA[base] + (va - VA0)

def sum4(body):
    ln = struct.unpack_from('<I', body, 0)[0]
    w = array.array('I'); w.frombytes(bytes(body[0x200:0x200 + ln]))
    return sum(w) & 0xFFFFFFFF

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('image'); ap.add_argument('--check', action='store_true'); ap.add_argument('--undo', action='store_true')
    ap.add_argument('--adresy', help='JSON z adresy.py (karta źródłowa); bez tego stałe X210ECNI.181')
    a = ap.parse_args()
    if a.adresy:
        import json
        ustaw(json.load(open(a.adresy)))
    with open(a.image, 'r+b' if not a.check else 'rb') as f:
        for base in COPIES:
            f.seek(base); ln = struct.unpack('<I', f.read(4))[0]
            f.seek(base); body = bytearray(f.read(0x200 + ln))
            if body[0x30:0x34] != b'SUM4':
                sys.exit('brak nagłówka SUM4 pod 0x%x' % base)
            zmian = 0
            for va, fab, nowy in EDITS:
                o = off(va, base) - base
                op, imm = body[o + 1], body[o]
                want_from, want_to = (nowy, fab) if a.undo else (fab, nowy)
                if op != 0xe0 or imm not in (fab, nowy):
                    sys.exit('0x%x VA 0x%08x: nieoczekiwane bajty %02x%02x - inna wersja firmware?' % (base, va, op, imm))
                if imm == want_from and fab != nowy and not a.check:
                    body[o] = want_to; zmian += 1
            txt = ''.join(chr(body[off(va, base) - base]) for va, _, _ in EDITS)
            print('0x%x: tekst "AT%s" %s' % (base, txt, '(sprawdzenie)' if a.check else '(%d zmian)' % zmian))
            if zmian:
                struct.pack_into('<I', body, 0x34, sum4(body))
                f.seek(base); f.write(body)

if __name__ == '__main__':
    main()
