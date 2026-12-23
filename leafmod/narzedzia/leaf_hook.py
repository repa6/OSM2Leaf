#!/usr/bin/env python3
"""leaf_hook.py - steering/panel keys -> LoadLibraryW of our DLLs on the card (X210ECNI.181).

  --site vr      TALK short on the map              -> \\SystemSD\\wb.dll
  --site ev      ZERO EMISSION key                   -> \\SystemSD\\wb.dll
  --site range   blue range button (ARRIVE_AREA)     -> \\SystemSD\\wb.dll (range display removed)
  --site vrlong  TALK long press on the map          -> \\SystemSD\\wb3.dll (--dll3)
  --site2 X      the listed sites load \\SystemSD\\wb2.dll (--dll2) instead
  --site auto    autostart: the first UI event after power-up loads \\SystemSD\\wba.dll (--dlla), once


Firmware X210ECNI.181 (ScreenStateCC.dll in image A on the card, both NB copies + SUM4),
and copies a DLL into the root of the card's FAT32 volume as WB.DLL.

  leaf_hook.py CARD.img --dll wb.dll            # patch in place
  leaf_hook.py CARD.img --check                 # show state, change nothing
  leaf_hook.py CARD.img --dll wb.dll --dll-only # only replace WB.DLL on the FAT volume

What changes in ScreenStateCC (VAs, X210ECNI.181):
  0x02b65b54  d0b1 (mov.l @(pool),r0 = ScreenState#38)  ->  6063 (mov r6,r0)
  pool 0x02b65e18  0x02ac4a00 ("VR")                   ->  0x02b49cb0 (trampoline)
  0x02b49cac  handler of SS_INTERRUPT_REDIRECT_ETCS_CC_ITR_CARD_OUT_INTERRUPT (Japanese ETC
              card reader, never raised on EU cars) is replaced by:
              rts; mov #0,r0 ; trampoline: r4=path, jmp LoadLibraryW stub (0x02b36180) ; path
Only the map-screen TALK handler (the one that calls showScreen(118,"VR") at 0x02b65b56) is
redirected; other screens keep the factory voice recognition.
"""
import argparse, struct, sys

SEC_VA = 0x02a91000          # ScreenStateCC sec0 realaddr
SEC_OFF = 0x012be200         # its card offset in NB00 (X210ECNI.181)
COPIES = (0x200000, 0x2000000)
NB_DELTA = {0x200000: 0, 0x2000000: 0x1e00000}
FAT_PART = 0x6400400
PATH = '\\SystemSD\\wb.dll'
LL_STUB = 0x02b36180
CAVE1 = 0x02b49cac          # handler of SS_INTERRUPT_REDIRECT_ETCS_CC_ITR_CARD_OUT_INTERRUPT (dead on EU)
TRAMP = 0x02b49cb0
TRAMP2 = 0x02b49ce4         # second trampoline (--dll2): sites in --site2 -> PATH2
PATH2 = '\\SystemSD\\wb2.dll'
EV_OWN = [False]
TRAMP3 = 0x02b49e2c         # third trampoline (--dll3): TALK long press -> PATH3
PATH3 = '\\SystemSD\\wb3.dll'
CAVE2 = 0x02b49e28          # handler of TIMEOUT_IMP_ETC_CARD_INSERT_ON_USE (Japanese ETC, dead on EU)
FACTORY_CAVE2 = bytes(56)   # bajty fabryczne czytane z karty (adresy.py), nie trzymane w repozytorium

def va2off(va, base):
    return SEC_OFF + NB_DELTA[base] + (va - SEC_VA)

SITES = {
    # TALK (VR short press) on the map: SetVariable(VAR_I_AGREE_MODE,"VR") at 0x02b65b56
    'vr': [(0x02b65b54, bytes.fromhex('b1d0'), struct.pack('<H', 0x6063)),         # mov r6,r0
           (0x02b65e18, struct.pack('<I', 0x02ac4a00), struct.pack('<I', TRAMP))],
    # ZERO EMISSION panel key (EV_CLICK interrupt): SetVariable(...,"EvMenu") at 0x02b476da
    'ev': [(0x02b476d8, bytes.fromhex('15d1'), struct.pack('<H', 0x6163)),         # mov r6,r1
           (0x02b4772c, struct.pack('<I', 0x02ae6fb0), struct.pack('<I', TRAMP))],
    # blue range button (SK_HWK_ARRIVE_AREA_CLICK 0x86a), common handler 0x02b69f64 (the map
    # state does not handle it itself): SetVariable(92,"false") at 0x02b6c916 -> trampoline,
    # and the following call 0x02c89ec0(ctx,1,0x1e6) that shows the range is removed (nop).
    'range': [(0x02b6c914, bytes.fromhex('32d1'), struct.pack('<H', 0x6163)),      # mov r6,r1
              (0x02b6cb9c, struct.pack('<I', 0x02acfe48), struct.pack('<I', TRAMP)),
              (0x02b6c926, bytes.fromhex('0b43'), bytes.fromhex('0900'))],          # jsr @r3 -> nop
    # TALK long press on the map (SK_HWK_VR_LONG_PRESS 0x877, map state 0x02b64710): instead of the
    # factory "voice recognition not available" path: jsr TRAMP3 (pool slot 0x02b65be0, whose 0x161/0x15f
    # constants were used only by this block), then bra to the function's "return 1" epilogue 0x02b65b12.
    'vrlong': [(0x02b65ba2, bytes.fromhex('b8d80b48090010d91895'), bytes.fromhex('0fd00b400900b3af0900')),
               (0x02b65be0, bytes.fromhex('61015f01'), struct.pack('<I', TRAMP3))],
}
SITES['auto'] = []          # autostart: edits built in edits()
SITE2 = []
SITE = ['vr']

# Autostart. Every call of StateContext::EventHandler in ScreenStateCC goes through the import
# thunk 0x02c89b54 (mov.l @(pool),r0; mov.l @r0,r0; jmp @r0, pool 0x02c89b5c = IAT 0x01cd81e4).
# The pool word is pointed at SLOT, which holds AUTO, so every UI event enters AUTO first:
# if the flag word is 0 it sets it to 1, calls LoadLibraryW(\\SystemSD\\wba.dll) once (r4/r5/pr
# saved, 16-byte home area for the MS SH-4 ABI) and then jumps to the real EventHandler through
# the IAT (so leafspy's runtime IAT hook keeps working). The flag lives in the unused tail of the
# last page of ScreenStateCC's .data (vsize ends at 0x01cfab94, page ends 0x01cfb000), so a missing
# DLL is tried once per power-up, not on every event. AUTO sits in the second dead ETC handler
# (TIMEOUT_IMP_ETC_CARD_INSERT_ON_USE, 0x02b49e28..0x02b49ecc incl. its literal pool), after the
# 56 bytes 'vrlong' may use; that handler's entry becomes rts (as with vrlong).
AUTO = 0x02b49e60
AUTO_FLAG = 0x01cfaff0
EVH_IAT = 0x01cd81e4
THUNK_POOL = 0x02c89b5c
PATHA = '\\SystemSD\\wba.dll'
FACTORY_AUTO = bytes(100)   # j.w.

def auto_code():
    c = struct.pack('<22H',
        0xd00b,   # 00 mov.l @(0x30),r0      r0 = &flag
        0x6102,   # 02 mov.l @r0,r1
        0x2118,   # 04 tst r1,r1
        0x8b0d,   # 06 bf 0x24               already tried -> real handler
        0xe101,   # 08 mov #1,r1
        0x2012,   # 0a mov.l r1,@r0          flag = 1 (before the call: never retried)
        0x4f22,   # 0c sts.l pr,@-r15
        0x2f46,   # 0e mov.l r4,@-r15
        0x2f56,   # 10 mov.l r5,@-r15
        0x7ff0,   # 12 add #-16,r15          home area for the callee
        0xd407,   # 14 mov.l @(0x34),r4      r4 = path
        0xd008,   # 16 mov.l @(0x38),r0      r0 = LoadLibraryW thunk
        0x400b,   # 18 jsr @r0
        0x0009,   # 1a nop
        0x7f10,   # 1c add #16,r15
        0x65f6,   # 1e mov.l @r15+,r5
        0x64f6,   # 20 mov.l @r15+,r4
        0x4f26,   # 22 lds.l @r15+,pr
        0xd005,   # 24 mov.l @(0x3c),r0      r0 = &IAT[EventHandler]
        0x6002,   # 26 mov.l @r0,r0
        0x402b,   # 28 jmp @r0
        0x0009)   # 2a nop
    c += struct.pack('<5I', AUTO, AUTO_FLAG, AUTO + 0x40, LL_STUB, EVH_IAT)   # 2c SLOT, 30, 34, 38, 3c
    c += (PATHA + '\0').encode('utf-16le')                                     # 40
    assert AUTO + len(c) <= CAVE2 + 0xa4
    return c

def edits():
    e = []   # (va, old_bytes, new_bytes)
    for site in SITE:
        for va, old, new in SITES[site]:
            if site in SITE2 and len(new) == 4 and new == struct.pack('<I', TRAMP):
                new = struct.pack('<I', TRAMP2)
            e.append((va, old, new))
    cave = bytearray()
    cave += struct.pack('<HH', 0x000b, 0xe000)              # CAVE1 (.181 0x2b49cac): rts ; mov #0,r0
    cave += struct.pack('<HHHH', 0xd401, 0xd002, 0x402b, 0x0009)  # tramp @CAVE1+4
    path_va = CAVE1 + 0x14
    cave += struct.pack('<II', path_va, LL_STUB)             # CAVE1+0xc, +0x10
    cave += (PATH + '\0').encode('utf-16le')                 # CAVE1+0x14
    if EV_OWN[0]:
        cave += bytes(TRAMP2 - CAVE1 - len(cave))            # pad to CAVE1+0x38
        cave += struct.pack('<HHHH', 0xd401, 0xd002, 0x402b, 0x0009)  # tramp2 @CAVE1+0x38
        cave += struct.pack('<II', CAVE1 + 0x48, LL_STUB)    # CAVE1+0x40, +0x44
        cave += (PATH2 + '\0').encode('utf-16le')           # CAVE1+0x48
    if 'vrlong' in SITE:
        c2 = bytearray(struct.pack('<HH', 0x000b, 0xe000))
        c2 += struct.pack('<HHHH', 0xd401, 0xd002, 0x402b, 0x0009)
        c2 += struct.pack('<II', CAVE2 + 0x14, LL_STUB)
        c2 += (PATH3 + '\0').encode('utf-16le')
        assert len(c2) == len(FACTORY_CAVE2)
        e.append((CAVE2, FACTORY_CAVE2, bytes(c2)))
    if 'auto' in SITE:
        ac = auto_code()
        e.append((AUTO, FACTORY_AUTO[:len(ac)], ac))
        e.append((THUNK_POOL, struct.pack('<I', EVH_IAT), struct.pack('<I', AUTO + 0x2c)))
        if 'vrlong' not in SITE:
            e.append((CAVE2, FACTORY_CAVE2[:4], struct.pack('<HH', 0x000b, 0xe000)))
    old = None  # filled from the card on first use (must match the factory bytes below)
    e.append((CAVE1, FACTORY_CAVE[:len(cave)], bytes(cave)))
    return e

# fabryczne bajty obsługi ETC (112 B od CAVE1) - czytane z karty przez adresy.py (ustaw())
FACTORY_CAVE = bytes(112)

def ustaw(A):
    """Adresy z adresy.py (JSON z karty źródłowej) zamiast stałych X210ECNI.181."""
    global SEC_VA, SEC_OFF, LL_STUB, CAVE1, TRAMP, TRAMP2, TRAMP3, CAVE2, AUTO, AUTO_FLAG, EVH_IAT, THUNK_POOL
    global FACTORY_CAVE, FACTORY_CAVE2, FACTORY_AUTO
    SEC_VA, SEC_OFF, LL_STUB = A['SEC_VA'], A['SEC_OFF'], A['LL_STUB']
    if A.get('CAVE1'):
        CAVE1 = A['CAVE1']; TRAMP, TRAMP2 = CAVE1 + 4, CAVE1 + 0x38
        FACTORY_CAVE = bytes.fromhex(A['CAVE1_FAB'])[:len(FACTORY_CAVE)]
    if A.get('CAVE2'):
        CAVE2 = A['CAVE2']; TRAMP3, AUTO = CAVE2 + 4, CAVE2 + 0x38
        c2 = bytes.fromhex(A['CAVE2_FAB'])
        FACTORY_CAVE2, FACTORY_AUTO = c2[:len(FACTORY_CAVE2)], c2[0x38:0x38 + len(FACTORY_AUTO)]
    AUTO_FLAG, EVH_IAT, THUNK_POOL = A.get('AUTO_FLAG'), A.get('EVH_IAT'), A.get('THUNK_POOL')
    S = {}
    if A.get('vr'):
        v = A['vr']
        S['vr'] = [(v['ins'], bytes.fromhex(v['ins_old']), struct.pack('<H', 0x6063)),
                   (v['pool'], struct.pack('<I', v['pool_old']), struct.pack('<I', TRAMP))]
    if A.get('ev'):
        v = A['ev']
        S['ev'] = [(v['ins'], bytes.fromhex(v['ins_old']), struct.pack('<H', 0x6163)),
                   (v['pool'], struct.pack('<I', v['pool_old']), struct.pack('<I', TRAMP))]
    if A.get('range'):
        v = A['range']
        S['range'] = [(v['ins'], bytes.fromhex(v['ins_old']), struct.pack('<H', 0x6163)),
                      (v['pool'], struct.pack('<I', v['pool_old']), struct.pack('<I', TRAMP)),
                      (v['jsr'], bytes.fromhex(v['jsr_old']), bytes.fromhex('0900'))]
    if A.get('vrlong'):
        v = A['vrlong']
        d1 = (v['slot'] - ((v['ins'] & ~3) + 4)) // 4          # mov.l @(slot),r0
        d2 = (v['epilog'] - (v['ins'] + 6 + 4)) // 2           # bra epilog (z ins+6)
        if not (0 <= d1 <= 255 and -2048 <= d2 < 2048):
            sys.exit('TALK długo: skok poza zasięgiem w tej wersji')
        S['vrlong'] = [(v['ins'], bytes.fromhex(v['old']),
                        struct.pack('<HHHHH', 0xd000 | d1, 0x400b, 0x0009, 0xa000 | (d2 & 0xfff), 0x0009)),
                       (v['slot'], bytes.fromhex(v['slot_old']), struct.pack('<I', TRAMP3))]
    for k in ('vr', 'ev', 'range', 'vrlong'):
        if k in S:
            SITES[k] = S[k]
        else:
            SITES.pop(k, None)

def sum4(buf, base):
    ln = struct.unpack_from('<I', buf, base)[0]
    import array
    w = array.array('I'); w.frombytes(bytes(buf[base + 0x200: base + 0x200 + ln]))
    return sum(w) & 0xFFFFFFFF, ln

def patch_image(f, check_only):
    state = []
    for base in COPIES:
        ln = struct.unpack_from('<I', rd(f, base, 4))[0]
        body = bytearray(rd(f, base, 0x200 + ln))
        if body[0x30:0x34] != b'SUM4':
            sys.exit('no SUM4 header at 0x%x' % base)
        changed = 0
        for va, old, new in edits():
            o = va2off(va, base) - base
            cur = bytes(body[o:o + len(new)])
            if cur == new:
                state.append('0x%x va 0x%08x: already patched' % (base, va))
                continue
            if cur != old[:len(new)]:
                sys.exit('0x%x va 0x%08x: unexpected bytes %s (want %s) - wrong firmware?'
                         % (base, va, cur.hex(), old[:len(new)].hex()))
            state.append('0x%x va 0x%08x: factory' % (base, va))
            if not check_only:
                body[o:o + len(new)] = new; changed += 1
        if changed:
            total, _ = sum4(body, 0)
            struct.pack_into('<I', body, 0x34, total)
            f.seek(base); f.write(body)
            state.append('0x%x: %d edit(s), SUM4=0x%08x' % (base, changed, total))
    print('\n'.join(state))

def rd(f, o, n):
    f.seek(o); return f.read(n)

# ---------------- FAT32: put WB.DLL in the root directory ----------------
def fat_part(f):
    mbr = rd(f, 0, 512)
    if mbr[510:512] == b'\x55\xaa':
        for i in range(4):
            e = mbr[446 + 16 * i:462 + 16 * i]
            if e[4] in (0x0b, 0x0c):
                return struct.unpack_from('<I', e, 8)[0] * 512
    return FAT_PART

def fat32_put(f, name83, data):
    FAT_PART = fat_part(f)
    bs = rd(f, FAT_PART, 512)
    bps, spc, res, nf = struct.unpack_from('<HBHB', bs, 11)
    spf = struct.unpack_from('<I', bs, 36)[0]; root = struct.unpack_from('<I', bs, 44)[0]
    fat0 = FAT_PART + res * bps; dat = fat0 + nf * spf * bps; cs = bps * spc
    fat = bytearray(rd(f, fat0, spf * bps))
    def nxt(c): return struct.unpack_from('<I', fat, 4 * c)[0] & 0x0fffffff
    def chain(c):
        out = []
        while 2 <= c < 0x0ffffff8: out.append(c); c = nxt(c)
        return out
    # find existing entry / free slot in root dir
    rclus = chain(root)
    slot = None; existing = None
    for ci, c in enumerate(rclus):
        raw = rd(f, dat + (c - 2) * cs, cs)
        for i in range(0, cs, 32):
            e = raw[i:i + 32]
            if e[0] in (0, 0xe5):
                if slot is None: slot = dat + (c - 2) * cs + i
                if e[0] == 0: break
                continue
            if e[11] != 0x0f and e[0:11] == name83:
                existing = (dat + (c - 2) * cs + i, struct.unpack_from('<H', e, 26)[0] |
                            (struct.unpack_from('<H', e, 20)[0] << 16))
        if existing: break
    if existing:   # free old chain
        for c in chain(existing[1]): struct.pack_into('<I', fat, 4 * c, 0)
        slot = existing[0]
    if slot is None:
        sys.exit('no free slot in root directory')
    need = max(1, (len(data) + cs - 1) // cs)
    free = []; c = 3
    total = len(fat) // 4
    while len(free) < need and c < total:
        if struct.unpack_from('<I', fat, 4 * c)[0] & 0x0fffffff == 0: free.append(c)
        c += 1
    if len(free) < need: sys.exit('card full')
    for i, cl in enumerate(free):
        struct.pack_into('<I', fat, 4 * cl, free[i + 1] if i + 1 < len(free) else 0x0fffffff)
        chunk = data[i * cs:(i + 1) * cs]
        f.seek(dat + (cl - 2) * cs); f.write(chunk + bytes(cs - len(chunk)))
    for k in range(nf):
        f.seek(fat0 + k * spf * bps); f.write(fat)
    ent = bytearray(32); ent[0:11] = name83; ent[11] = 0x20
    struct.pack_into('<H', ent, 20, free[0] >> 16); struct.pack_into('<H', ent, 26, free[0] & 0xffff)
    struct.pack_into('<I', ent, 28, len(data))
    struct.pack_into('<HH', ent, 22, 0, 0x5d95)  # time 00:00, date 2026-12-21
    struct.pack_into('<HH', ent, 14, 0, 0x5d95); struct.pack_into('<H', ent, 18, 0x5d95)
    f.seek(slot); f.write(ent)
    print('FAT32: %s %d bytes in cluster %d%s' % (name83.decode().strip(), len(data), free[0],
          ' (replaced)' if existing else ''))

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('card'); ap.add_argument('--dll'); ap.add_argument('--check', action='store_true')
    ap.add_argument('--dll-only', action='store_true')
    ap.add_argument('--site', default='vr', help='vr, ev or vr,ev')
    ap.add_argument('--dll2', help='file copied as \\SystemSD\\wb2.dll, loaded by the sites in --site2')
    ap.add_argument('--dll3', help='file copied as \\SystemSD\\wb3.dll, loaded by TALK long press (site vrlong)')
    ap.add_argument('--dlla', help='file copied as \\SystemSD\\wba.dll, loaded at power-up (site auto)')
    ap.add_argument('--put', action='append', default=[], help='NAME.EXT=file: also copy a file to the card root')
    ap.add_argument('--site2', default='', help='sites that load wb2.dll instead of wb.dll, e.g. range')
    ap.add_argument('--adresy', help='JSON z adresy.py (karta źródłowa); bez tego stałe X210ECNI.181')
    a = ap.parse_args()
    import json
    if a.adresy:
        ustaw(json.load(open(a.adresy)))
    else:                                   # adresy prosto z tej karty (wymaga narzędzi OSM2Leaf)
        import adresy as AD
        A = AD.rozwiaz(AD.Obraz(a.card, AD.domyslny_osm2leaf()))
        ustaw(json.loads(json.dumps(A, default=str)))
    SITE[:] = a.site.split(',')
    for x in SITE:
        if x != 'auto' and x not in SITES:
            sys.exit('miejsce %s niedostępne na tej karcie' % x)
    SITE2[:] = [x for x in a.site2.split(',') if x]
    for x in SITE2:
        if x not in SITE: SITE.append(x)
    EV_OWN[0] = bool(SITE2)
    with open(a.card, 'r+b' if not a.check else 'rb') as f:
        if not a.dll_only:
            patch_image(f, a.check)
        if a.dll and not a.check:
            fat32_put(f, b'WB      DLL', open(a.dll, 'rb').read())
        if a.dll2 and not a.check:
            fat32_put(f, b'WB2     DLL', open(a.dll2, 'rb').read())
        if a.dll3 and not a.check:
            fat32_put(f, b'WB3     DLL', open(a.dll3, 'rb').read())
        if a.dlla and not a.check:
            fat32_put(f, b'WBA     DLL', open(a.dlla, 'rb').read())
        for spec in a.put:
            if a.check: break
            name, path = spec.split('=', 1)
            base, ext = (name.upper().split('.') + [''])[:2]
            if len(base) > 8 or len(ext) > 3: sys.exit('--put: %s is not an 8.3 name' % name)
            fat32_put(f, (base.ljust(8) + ext.ljust(3)).encode(), open(path, 'rb').read())

if __name__ == '__main__':
    main()
