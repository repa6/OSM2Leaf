"""Nissan Leaf ZE0 widziany z góry (własny rysunek leafmod, GPL-3.0-or-later) - znacznik auta na mapie.
Auto przodem do góry, w układzie (W+4)*SS x (L+4)*SS jak mkleaf.leaf z OSM2Leaf."""
import math
from PIL import Image, ImageDraw
SS = 8
BODY = (28, 30, 34, 255)        # Super Black
SHINE = (72, 72, 76, 255)       # odblask na masce i dachu
EDGE = (214, 218, 224, 255)     # jasny obrys: czarne auto widać na ciemnej mapie
GLASS = (80, 84, 90, 255)     # szyby (ciemne, ale jaśniejsze od lakieru)
LAMP = (236, 244, 255, 255)     # reflektory LED
DRL = (150, 200, 255, 255)      # niebieska wstawka reflektora
TAIL = (255, 52, 52, 255)
PORT = (60, 120, 210, 255)      # klapka gniazda ładowania z niebieskim znaczkiem


def leaf(L=44, W=22):
    w, h = (W + 4) * SS, (L + 4) * SS
    im = Image.new('RGBA', (w, h), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    s = SS; x0, y0 = 2 * s, 2 * s
    X = lambda f: x0 + f * W * s
    Y = lambda f: y0 + f * L * s
    # sylwetka: tępy, szeroki przód z błotnikami, lekko wcięta kabina, pełny zaokrąglony tył
    prof = [  # (y, pół-szerokość)
        (0.00, 0.30), (0.015, 0.40), (0.04, 0.46), (0.09, 0.495), (0.20, 0.50), (0.30, 0.49),
        (0.38, 0.475), (0.55, 0.475), (0.70, 0.49), (0.80, 0.50), (0.90, 0.49), (0.955, 0.46),
        (0.985, 0.40), (1.00, 0.30)]
    right = [(X(0.5 + hw), Y(y)) for y, hw in prof]
    left = [(X(0.5 - hw), Y(y)) for y, hw in reversed(prof)]
    body = right + left
    d.polygon(body, fill=EDGE)
    # wnętrze lakieru o 1 px mniejsze (obrys)
    e = 1.5 * s
    inner = [(X(0.5 + hw) - e, Y(y) + (e if y < 0.05 else -e if y > 0.95 else 0)) for y, hw in prof]
    inner += [(X(0.5 - hw) + e, Y(y) + (e if y < 0.05 else -e if y > 0.95 else 0)) for y, hw in reversed(prof)]
    d.polygon(inner, fill=BODY)
    # lusterka na wysokości słupka A
    for sx in (-1, 1):
        cx = X(0.5 + sx * 0.50)
        d.polygon([(cx, Y(0.30)), (cx + sx * 3.0 * s, Y(0.31)), (cx + sx * 2.8 * s, Y(0.35)), (cx, Y(0.35))], fill=EDGE)
    # duże reflektory na błotnikach (łezki od narożnika nosa w stronę szyby)
    for sx in (-1, 1):
        o = lambda f: 0.5 + sx * f
        d.polygon([(X(o(0.26)), Y(0.025)), (X(o(0.40)), Y(0.025)), (X(o(0.45)), Y(0.08)), (X(o(0.44)), Y(0.21)),
                   (X(o(0.37)), Y(0.25)), (X(o(0.30)), Y(0.12))], fill=LAMP)
        d.line([(X(o(0.385)), Y(0.07)), (X(o(0.40)), Y(0.17))], fill=DRL, width=int(0.9 * s))
    # klapka gniazda ładowania na środku nosa
    d.rounded_rectangle((X(0.41), Y(0.02), X(0.59), Y(0.075)), 1.2 * s, fill=PORT)
    # przeszklenie: szeroka szyba przednia, boczne szyby wzdłuż węższej kabiny, krótka tylna
    gh = [(X(0.17), Y(0.28)), (X(0.83), Y(0.28)), (X(0.78), Y(0.42)), (X(0.77), Y(0.78)), (X(0.74), Y(0.87)),
          (X(0.26), Y(0.87)), (X(0.23), Y(0.78)), (X(0.22), Y(0.42))]
    d.polygon(gh, fill=GLASS)
    # dach: lakier z odblaskiem
    d.rounded_rectangle((X(0.255), Y(0.42), X(0.745), Y(0.785)), 2.2 * s, fill=BODY)
    d.rounded_rectangle((X(0.36), Y(0.46), X(0.64), Y(0.72)), 1.6 * s, fill=SHINE)
    # spojler z panelem słonecznym nad tylną szybą
    d.rectangle((X(0.24), Y(0.79), X(0.76), Y(0.815)), fill=(44, 66, 120, 255))
    # odblask na masce
    d.polygon([(X(0.34), Y(0.10)), (X(0.66), Y(0.10)), (X(0.62), Y(0.23)), (X(0.38), Y(0.23))], fill=SHINE)
    # lampy tylne: wąskie, pionowe, w narożnikach klapy
    for sx in (-1, 1):
        o = lambda f: 0.5 + sx * f
        d.polygon([(X(o(0.41)), Y(0.86)), (X(o(0.46)), Y(0.88)), (X(o(0.44)), Y(0.965)), (X(o(0.37)), Y(0.975))],
                  fill=TAIL)
    return im


if __name__ == '__main__':
    import sys
    im = leaf()
    big = Image.new('RGBA', (im.width * 2 + 60, im.height + 40), (205, 205, 195, 255))
    big.alpha_composite(im, (20, 20))
    sm = im.resize((im.width // SS, im.height // SS), Image.LANCZOS).resize((im.width, im.height), Image.NEAREST)
    big.alpha_composite(sm, (im.width + 40, 20))
    big.save(sys.argv[1] if len(sys.argv) > 1 else '/tmp/leafze0.png')
