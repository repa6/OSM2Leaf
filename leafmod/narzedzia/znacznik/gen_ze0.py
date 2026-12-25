"""Znaczniki auta (czarny Leaf ZE0) dopasowane do miejsca strzałek na karcie.
    gen_ze0.py OSM2LEAF CARD OUTDIR"""
import sys, os
ol, card, out = sys.argv[1:4]
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
src = os.path.join(ol, 'skins', 'green-grid', 'car-leaf', 'src')
sys.path.insert(0, src); sys.path.insert(0, os.path.join(ol, 'tools'))
import leaf_ze0, mkleaf
mkleaf.leaf = leaf_ze0.leaf
mkleaf.SIDE = (10, 10, 12, 255)
import rom_png as RP, place, gen
os.makedirs(out, exist_ok=True)
data = RP.load(card); table = RP.check_copies(data)
two = [i for i, t in enumerate(table) if t[2:] == (95, 95)]; three = [i for i, t in enumerate(table) if t[2:] == (95, 56)]
assert len(two) == 128 and len(three) == 48, (len(two), len(three))
def fit(base, dark, room):
    for q, alpha in ((32, True), (48, True), (64, True), (64, False), (96, False), (128, False)):
        im = base.copy()
        if not alpha:
            d = im.load()
            for y in range(im.height):
                for x in range(im.width):
                    p = d[x, y]; d[x, y] = p[:3] + ((255,) if p[3] >= 110 else (0,))
        b = place.pngsize(gen.quant(im, dark=dark, q=q))
        if len(b) <= room: return b, (q, alpha)
    return None, None
stats = {}; zle = []
for k, i in enumerate(two):
    h = (180 + (k // 2) * 5.625) % 360
    b, how = fit(place.frame(h, back=21, hard=False, L=44, W=22), k % 2 == 1, RP._room(data, table, i))
    if not b: zle.append(i); continue
    stats[how] = stats.get(how, 0) + 1; open('%s/%03d.png' % (out, i), 'wb').write(b)
for k, i in enumerate(three):
    b, how = fit(gen.view3d((k // 2) * 15), k % 2 == 1, RP._room(data, table, i))
    if not b: zle.append(i); continue
    stats[how] = stats.get(how, 0) + 1; open('%s/%03d.png' % (out, i), 'wb').write(b)
print(stats, 'nie mieszcza sie:', zle)
sys.exit(1 if zle else 0)
