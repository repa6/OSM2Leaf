#!/usr/bin/env python3
"""leaf_log.py OBRAZ_KARTY|URZĄDZENIE [katalog] - wyciąga logi i pliki naszych programów (WB*.TXT, WB*.LOG)
z wolumenu FAT32 karty (offset z MBR). Działa na obrazie i na odblokowanej karcie (/dev/sdX)."""
import os, struct, sys
img = open(sys.argv[1], 'rb')
outdir = sys.argv[2] if len(sys.argv) > 2 else '.'
os.makedirs(outdir, exist_ok=True)
def rd(o, n): img.seek(o); return img.read(n)
base = struct.unpack_from('<I', rd(0, 512), 0x1c6)[0] * 512
bs = rd(base, 512); bps, spc, res, nf = struct.unpack_from('<HBHB', bs, 11)
spf = struct.unpack_from('<I', bs, 36)[0]; root = struct.unpack_from('<I', bs, 44)[0]
fat0 = base + res * bps; dat = fat0 + nf * spf * bps; cs = bps * spc
fat = rd(fat0, spf * bps)
def chain(c):
    out = []
    while 2 <= c < 0x0ffffff8: out.append(c); c = struct.unpack_from('<I', fat, 4 * c)[0] & 0x0fffffff
    return out
raw = b''.join(rd(dat + (c - 2) * cs, cs) for c in chain(root))
n = 0
for i in range(0, len(raw), 32):
    e = raw[i:i + 32]
    if e[0] == 0: break
    if e[11] == 0x0f or e[0] == 0xe5 or e[11] & 0x10: continue
    base8, ext = e[0:8].decode('ascii', 'replace').strip(), e[8:11].decode('ascii', 'replace').strip()
    if not base8.startswith('WB') or ext not in ('TXT', 'LOG'): continue
    cl = struct.unpack_from('<H', e, 26)[0] | (struct.unpack_from('<H', e, 20)[0] << 16)
    sz = struct.unpack_from('<I', e, 28)[0]
    data = b''.join(rd(dat + (c - 2) * cs, cs) for c in chain(cl))[:sz]
    name = base8 + '.' + ext
    open(os.path.join(outdir, name), 'wb').write(data); print('%s: %d B' % (name, sz)); n += 1
if not n: print('brak plików WB*.TXT / WB*.LOG na karcie')
