#!/usr/bin/env python3
"""can_decode.py WB_CAN.TXT [--all] - dekoduje log z wb_canlog.dll (ramki CAR-CAN widziane przez nawigację).
Pola wg NJbubo/leaf_can_bus_messages (CAR-can_AZE0.dbc) - na ZE0 do potwierdzenia jazdą.
Bez --all wypisuje tylko wiersze z ramek 5B3/510/5C5/5C0/54A z dekodowaniem."""
import sys

def bits_le(d, start, length):        # DBC @1 (Intel): bit start = LSB
    v = int.from_bytes(d, 'little')
    return (v >> start) & ((1 << length) - 1)

def bits_be(d, start, length):        # DBC @0 (Motorola): start = MSB bit, numeracja 8*byte+bit
    v = 0; pos = start
    for _ in range(length):
        byte, bit = divmod(pos, 8)
        v = (v << 1) | ((d[byte] >> bit) & 1)
        if bit == 0: pos = (byte + 1) * 8 + 7
        else: pos -= 1
    return v

def dec(i, d):
    if i == 0x5B3:
        gids = bits_be(d, 32, 9)
        return ('pack %.2f°C  SOH %d%%  GIDs %d (%.2f kWh)  pasek %d  mux 0x%02x'
                % (bits_le(d, 0, 8) * 0.25, bits_le(d, 9, 7), gids, gids * 0.08, bits_le(d, 51, 5), d[7]))
    if i == 0x510:
        return ('klima %.2f kW (aktywna %d)  zewn %.1f°C' % (bits_le(d, 25, 6) * 0.25, bits_le(d, 31, 1), d[7] * 0.5 - 40))
    if i == 0x5C5:
        return 'przebieg %d  ręczny %d' % (bits_be(d, 15, 24), bits_le(d, 2, 1))
    if i == 0x5C0:
        mux = bits_le(d, 6, 2)
        return ('mux %d  temp %d°C  ogniwo %d mV  Ah %.1f  DTC 0x%02x'
                % (mux, bits_le(d, 17, 7) - 40, bits_le(d, 42, 6) * 40 + 1900, bits_le(d, 24, 8) * 0.6, d[7]))
    if i == 0x54A:
        return 'nastawa klimy %d  temp kabiny(AC) %d' % (d[4], d[7])
    if i == 0x260:
        return 'moc dost. %d kW  rekup. dost. %d kW' % (d[0], d[1])
    return ''

def main():
    show_all = '--all' in sys.argv
    for l in open(sys.argv[1], errors='replace'):
        p = l.split()
        if len(p) != 4 or len(p[3]) != 16:
            print(l.rstrip()); continue
        t, i, v, h = int(p[0]), int(p[1], 16), p[2], bytes.fromhex(p[3])
        s = dec(i, h)
        if s or show_all:
            print('%8.1f s  %03X %s  %s  %s' % (t / 1000, i, v, p[3], s))

if __name__ == '__main__':
    main()
