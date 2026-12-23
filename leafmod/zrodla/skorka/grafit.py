"""Skórka grafitowa z oliwkowej: piksele, które oliwka zmieniła względem pl.skn i które są oliwkowe,
dostają odcień grafitu (ta sama jasność, prawie zerowe nasycenie, lekko chłodny)."""
import sys, io, zlib, numpy as np
sys.path.insert(0, '/home/claude/neutrinus/OSM2Leaf/tools')
import skin_recolour as R
from PIL import Image
OLI, PL, OUT = sys.argv[1:4]
HUE = float(sys.argv[4]) if len(sys.argv) > 4 else 215     # odcień grafitu
SAT = float(sys.argv[5]) if len(sys.argv) > 5 else 0.07    # maks. nasycenie
O = open(OLI, 'rb').read(); P = open(PL, 'rb').read(); IO = R.images(O); IP = R.images(P)
KEY = 0x03FF

def dec(d, r):
    n, o, fmt, w, h, ln = r; b = d[o+4:o+4+ln]
    if b[:8] == R.PNG_SIG:
        im = Image.open(io.BytesIO(b)); return 'png', im.mode, np.array(im.convert('RGBA'))
    if b[:1] == b'\x78':
        raw = zlib.decompress(b)
        if len(raw) != w*h*2: return None
        v = np.frombuffer(raw, '<u2').reshape(h, w)
        rgb = np.dstack([(v >> 11) << 3, ((v >> 5) & 63) << 2, (v & 31) << 3]).astype(np.uint8)
        a = np.where(v == KEY, 0, 255).astype(np.uint8)
        return '565', v, np.dstack([rgb, a])
    return None

def hsv(a):
    a = a.astype(np.float32)/255; r, g, b = a[..., 0], a[..., 1], a[..., 2]
    mx = a.max(-1); mn = a.min(-1); d = mx-mn; h = np.zeros_like(mx); m = d > 1e-6
    rm = (mx == r) & m; gm = (mx == g) & m & ~rm; bm = m & ~rm & ~gm
    h[rm] = ((g-b)[rm]/d[rm]) % 6; h[gm] = (b-r)[gm]/d[gm]+2; h[bm] = (r-g)[bm]/d[bm]+4
    return h*60, np.where(mx > 0, d/np.maximum(mx, 1e-6), 0), mx

def rgb(h, s, v):
    h = (h/60) % 6; i = np.floor(h); f = h-i; p = v*(1-s); q = v*(1-f*s); t = v*(1-(1-f)*s)
    out = np.zeros(h.shape+(3,), np.float32)
    for k, (x, y, z) in enumerate([(v, t, p), (q, v, p), (p, v, t), (p, q, v), (t, p, v), (v, p, q)]):
        m = i == k; out[..., 0][m] = x[m]; out[..., 1][m] = y[m]; out[..., 2][m] = z[m]
    return (np.clip(out, 0, 1)*255+0.5).astype(np.uint8)

repl = {}; stat = [0, 0]
for i, (ro, rp) in enumerate(zip(IO, IP)):
    bo = O[ro[1]+4:ro[1]+4+ro[5]]; bp = P[rp[1]+4:rp[1]+4+rp[5]]
    if bo == bp: continue
    do = dec(O, ro); dp = dec(P, rp)
    if do is None: continue
    a = do[2]; h, s, v = hsv(a[..., :3])
    zm = np.ones(a.shape[:2], bool)
    if dp is not None and dp[2].shape == a.shape:
        zm = np.any(dp[2] != a, -1)
    oliw = (h > 38) & (h < 110) & (s > 0.04) & zm & (a[..., 3] > 0)
    if not oliw.any(): continue
    nh = np.where(oliw, HUE, h); ns = np.where(oliw, np.minimum(s*0.3, SAT), s)
    nv = np.where(oliw, v*(0.97 + 0.03*(1-s)), v)
    nr = rgb(nh, ns, nv)
    nr[~oliw] = a[..., :3][~oliw]
    if do[0] == '565':
        im = Image.fromarray(nr, 'RGB'); src = do[1]
        out = (nr[..., 0].astype(np.uint16) >> 3 << 11) | (nr[..., 1].astype(np.uint16) >> 2 << 5) | (nr[..., 2].astype(np.uint16) >> 3)
        out[src == KEY] = KEY
        im = Image.fromarray(np.dstack([(out >> 11) << 3, ((out >> 5) & 63) << 2, (out & 31) << 3]).astype(np.uint8), 'RGB')
        stat[1] += 1
    else:
        mode = do[1]
        im = Image.fromarray(np.dstack([nr, a[..., 3]]), 'RGBA')
        if mode == 'RGB': im = im.convert('RGB')
        stat[0] += 1
    b = io.BytesIO(); im.save(b, 'PNG', compress_level=9); repl[i] = b.getvalue()
new, st = R.recolour(O, None, repl)
open(OUT, 'wb').write(new)
print('png', stat[0], 'rgb565', stat[1], st, len(O), len(new))
