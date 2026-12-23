"""Animacja startowa z własnego rysunku kreskowego (PNG).

Rysunek -> ścieżki wektorowe (lm/kreska.py) -> 35 klatek 800x480 w stylu oliwki
(linie rysują się od najdłuższych, potem napis i kreska) -> plik .001 (opng.py build).
Rysunek zostaje u użytkownika (leafmod-dane/rysunki), nie jest częścią paczki.
"""
import math
import os
import shutil

import numpy as np

from . import konf as K

W, H = 800, 480
KLATKI = 35
CZASY = [400] + [70] * 33 + [2290]          # jak fabryczna: 5000 ms
LINIA = (176, 186, 128)
TEKST = (220, 224, 200)
PRZYGASZONY = (130, 138, 100)
TLO, POZIOMICE = (10, 11, 8), (30, 33, 23)
DETALE = [('1.0', 'Pełny rysunek'), ('0.6', 'Nieco uproszczony (bez drobnych kresek)'),
          ('0.35', 'Mocno uproszczony (tylko główne linie)')]
RYSUNKI = os.path.join(K.DANE, 'rysunki')


def _ease(x):
    return 0.0 if x <= 0 else 1.0 if x >= 1 else 0.5 - 0.5 * math.cos(math.pi * x)


def zachowaj(png):
    """Kopiuje rysunek do leafmod-dane/rysunki, żeby plan karty działał dalej. Zwraca nową ścieżkę."""
    os.makedirs(RYSUNKI, exist_ok=True)
    baza = K.slug(os.path.splitext(os.path.basename(png))[0]) or 'rysunek'
    dst = os.path.join(RYSUNKI, '%s-%s.png' % (baza, K.sha16(png)[:6]))
    if os.path.abspath(png) != os.path.abspath(dst):
        shutil.copyfile(png, dst)
    return dst


def klatki(png, detal=0.6, napis='LEAF', podpis='ZERO EMISSION'):
    """Zwraca listę 35 obrazów PIL (800x480)."""
    import cairocffi as cairo
    from PIL import Image, ImageDraw, ImageFont
    from . import kreska

    ch, (x0, y0, x1, y1) = kreska.sciezki(png, float(detal))
    if not ch:
        raise SystemExit('na rysunku %s nie znaleziono linii' % png)
    # rysunek w polu 640x250 nad napisem
    S = min(640 / max(1, x1 - x0), 250 / max(1, y1 - y0))
    ox = (W - (x1 - x0) * S) / 2 - x0 * S
    oy = 300 - (y1 - y0) * S - y0 * S
    sc = [c * S + [ox, oy] for c in ch]
    dl = np.array([float(np.linalg.norm(np.diff(c, axis=0), axis=1).sum()) for c in sc])
    kol = np.argsort(-dl)
    start, czas = np.zeros(len(sc)), np.zeros(len(sc))
    for r, i in enumerate(kol):
        start[i] = 0.55 * r / len(sc)
        czas[i] = 0.25 + 0.2 * dl[i] / dl.max()
    gr = max(1.8, min(2.6, 2.2 * S / 1.3))

    tlo = np.zeros((H, W, 3), np.uint8)
    tlo[:] = TLO
    try:
        c = np.array(Image.open(K.zasob('animacje', 'tlo.png')).split()[-1].resize((W, H))) > 110
        tlo[c] = POZIOMICE
    except OSError:
        pass
    cz = K.zasob('animacje', 'czcionki')
    # B612 nie ma polskich liter - wtedy Fira Sans
    pl = any(ord(ch) > 127 for ch in (napis or '') + (podpis or ''))
    f1 = ImageFont.truetype(os.path.join(cz, 'FiraSans-Bold.ttf' if pl else 'B612-Bold.ttf'), 68 if pl else 64)
    f2 = ImageFont.truetype(os.path.join(cz, 'FiraSans-Regular.ttf' if pl else 'B612-Regular.ttf'), 22 if pl else 20)

    def rysuj(p):
        s = cairo.ImageSurface(cairo.FORMAT_RGB24, W, H)
        buf = np.frombuffer(s.get_data(), np.uint8).reshape(H, W, 4)
        buf[..., 0], buf[..., 1], buf[..., 2] = tlo[..., 2], tlo[..., 1], tlo[..., 0]
        s.mark_dirty()
        cr = cairo.Context(s)
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.set_line_join(cairo.LINE_JOIN_ROUND)
        cr.set_line_width(gr)
        cr.set_source_rgb(*[v / 255 for v in LINIA])
        for i, pts in enumerate(sc):
            f = 1.0 if p >= 1 else _ease((p - start[i]) / czas[i])
            if f <= 0:
                continue
            n = max(2, int(round(len(pts) * f)))
            cr.move_to(*pts[0])
            for q in pts[1:n]:
                cr.line_to(*q)
            cr.stroke()
        s.flush()
        return Image.fromarray(buf[..., 2::-1].copy())

    out = []
    for k in range(KLATKI):
        t = -1.0 if k == 0 else 1.0 if k == KLATKI - 1 else (k - 1) / (KLATKI - 3)
        im = rysuj(min(1.0, max(0.0, t / 0.62)))
        d = ImageDraw.Draw(im)
        pt, pk = _ease((t - 0.62) / 0.25), _ease((t - 0.75) / 0.25)
        if napis and pt > 0:
            col = tuple(int(TLO[0] + (c - TLO[0]) * pt) for c in TEKST)
            d.text(((W - d.textlength(napis, font=f1)) / 2, 335), napis, font=f1, fill=col)
        if pk > 0:
            bw = int(260 * pk)
            d.rectangle([400 - bw, 420, 400 + bw, 422], fill=LINIA)
            if pk >= 1 and podpis:
                d.text(((W - d.textlength(podpis, font=f2)) / 2, 436), podpis, font=f2, fill=PRZYGASZONY)
        out.append(im)
    return out


def podglad(png, gif, **kw):
    kl = klatki(png, **kw)
    kl[0].save(gif, save_all=True, append_images=kl[1:], duration=CZASY, loop=0)
    return gif


def zbuduj(png, wzor, wyjscie, opng, log=None, **kw):
    """wzor = oryginalna animacja .001 z karty (nagłówek), opng = ścieżka do opng.py."""
    kat = os.path.join(K.PRACA, 'animacja-klatki')
    shutil.rmtree(kat, ignore_errors=True)
    os.makedirs(kat)
    for i, im in enumerate(klatki(png, **kw)):
        im.save(os.path.join(kat, 'f%02d.png' % i))
    K.py(opng, 'build', '--like', wzor, '--frames', kat, '-o', wyjscie, log=log, opis='pakowanie animacji')
    if os.path.getsize(wyjscie) > 4198400:
        raise SystemExit('animacja za duża (%d B, max 4198400) - spróbuj mocniej uproszczonego rysunku'
                         % os.path.getsize(wyjscie))
    return wyjscie
