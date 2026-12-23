"""Poprawka obrazków formatu 0x37 (zlib, 16 bit): wyświetlacz czyta je jako X1R5G5B5
(bit 15 = półprzezroczystość ~65%), nie RGB565. Bierze fabryczny obrazek (pl.skn), przemalowuje
niebieskie piksele na docelowy odcień, zachowuje bit 15 i klucz 0x03FF."""
import sys, io, zlib, numpy as np
sys.path.insert(0, '/home/claude/neutrinus/OSM2Leaf/tools')
import skin_recolour as R
from PIL import Image
sys.argv += []
SKN, PL, OUT, CEL = sys.argv[1:5]          # CEL: grafit | oliwka
WLASNE = {381: '/home/claude/icons/out_oliwka/0381.png'}
NIE_RUSZAJ = {1583}                          # tło zegara: fabryczny granat (ramka zegara z programu)
S = bytearray(open(SKN, 'rb').read()); P = open(PL, 'rb').read(); IS = R.images(S); IP = R.images(P)
KEY = 0x03FF
exec(open('/home/claude/grafit/grafit.py').read().split("O = open")[0].split("OLI, PL, OUT")[0])
src = open('/home/claude/grafit/grafit.py').read()
exec(src[src.index('def hsv'):src.index('repl = {}')])

def na_cel(rgb, tylko_niebieskie):
    h, s, v = hsv(rgb)
    if tylko_niebieskie: m = (h > 169) & (h < 275) & (s > 0.12)
    else: m = (h > 38) & (h < 110) & (s > 0.04)          # własny oliwkowy rysunek
    if CEL == 'grafit':
        nh, ns, nv = 215.0, np.minimum(s*0.3, 0.07), v*(0.92 if tylko_niebieskie else 1.0)
    else:
        nh, ns, nv = 68.0, s*0.55, v*0.92
        if not tylko_niebieskie: return rgb
    out = rgb.copy(); n = rgb_(np.where(m, nh, h), np.where(m, ns, s), np.where(m, nv, v)); out[m] = n[m]
    return out
rgb_ = rgb
WLASNE_RAW = {}
for i, r in enumerate(IP):
    n, o, fmt, w, hh, ln = r
    if fmt != 0x37 or i in NIE_RUSZAJ: continue
    b = P[o+4:o+4+ln]
    if b[:1] != b'\x78': continue
    raw = zlib.decompress(b)
    if len(raw) != w*hh*2: continue
    v = np.frombuffer(raw, '<u2').reshape(hh, w).copy()
    if i in WLASNE:
        im = np.array(Image.open(WLASNE[i]).convert('RGB').resize((w, hh)))
        im = na_cel(im, False); a = np.zeros((hh, w), np.uint16); key = np.zeros((hh, w), bool)
    else:
        a = v & 0x8000; key = v == KEY
        im = np.dstack([((v >> 10) & 31) << 3, ((v >> 5) & 31) << 3, (v & 31) << 3]).astype(np.uint8)
        im = im | (im >> 5)
        im = na_cel(im, True)
    im = im.astype(np.uint16)
    nv = a | (im[..., 0] >> 3 << 10) | (im[..., 1] >> 3 << 5) | (im[..., 2] >> 3)
    nv[key] = KEY
    WLASNE_RAW[i] = zlib.compress(nv.astype('<u2').tobytes(), 9)
# skin_recolour przyjmuje tylko PNG i koduje je jako RGB565 - podstawiamy gotowe dane
tok = {}
def fake_png(i, w, h):
    b = io.BytesIO(); Image.new('RGB', (w, h), (i % 256, i // 256 % 256, 7)).save(b, 'PNG'); return b.getvalue()
repl = {}
for i, z in WLASNE_RAW.items():
    p = fake_png(i, IS[i][3], IS[i][4]); repl[i] = p; tok[p] = z
R.rgb565_from_png = lambda blob: tok[blob]
new, st = R.recolour(bytes(S), None, repl)
open(OUT, 'wb').write(new); print(CEL, 'obrazków 1555:', len(WLASNE_RAW), st)
