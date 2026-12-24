#!/usr/bin/env python3
"""lektor_gemini.py - cały polski lektor nawigacji z Gemini TTS (Cloud Text-to-Speech).

Zastąpione przez lektor.py (paczki lektora, wybór w kreatorze). Nagrania z tego skryptu przeniesiesz:
  lektor.py importuj ~/leaf/work-pl-ui/wavs-gemini --nazwa gemini-callirrhoe --zrodlo "Google Cloud TTS (Gemini)"

Dla każdego tłumaczonego klipu z voice-pl.tsv (kolumna 3; poprawki z zasoby/teksty/lektor-poprawki.tsv
mają pierwszeństwo) robi nagranie głosem i stylem wybranym w porównaniu (domyślnie Callirrhoe,
"nawigacja-pl", gemini-3.1-flash-tts-preview) i zapisuje je jako NNN.wav, 22 050 Hz mono, tak jak
kreator oczekuje w ~/leaf/work-pl-ui/wavs.

  lektor_gemini.py [--glos Callirrhoe] [--styl nawigacja-pl] [--watki 4] [--tylko 264,187] [--nadpisz]
  lektor_gemini.py --zastosuj        # gotowe nagrania do wavs/ (Piper zostaje w wavs-piper/)

Najpierw nagrywa do ~/leaf/work-pl-ui/wavs-gemini (już zrobione pomija, więc można przerwać i wznowić).
Każde nagranie sprawdza długością względem tekstu; zbyt długie (model coś dopowiedział) albo zbyt
krótkie powtarza do 3 razy, a te, które dalej odstają, wypisuje w raport.txt do odsłuchania
(glos_odsluch.py, klik na słowo).

Klucz: konto serwisowe z integracji Google Cloud w HA (/mnt/z/.storage) albo CLOUD_TTS_KEY.
"""
import argparse
import array
import concurrent.futures as cf
import json
import os
import shutil
import sys
import threading
import time
import wave

LEAF = os.path.expanduser('~/leaf')
TU = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TU)
import glos_gemini as GG  # noqa: E402

RATE = 22050


def oczekiwane_s(tekst):
    """Spodziewana długość wypowiedzi: ok. 14 znaków/s plus wejście i wybrzmienie."""
    return 0.35 + len(tekst.strip()) / 14.0


def przelicz(pcm, z, do):
    if z == do:
        return pcm
    try:
        import numpy as np
        x = np.asarray(pcm, dtype=np.float64)
        try:
            from scipy.signal import resample_poly
            from math import gcd
            g = gcd(z, do)
            y = resample_poly(x, do // g, z // g)
        except ImportError:
            n = int(len(x) * do / z)
            y = np.interp(np.arange(n) * z / do, np.arange(len(x)), x)
        return [int(v) for v in np.clip(np.round(y), -32768, 32767)]
    except ImportError:
        import glos_porownanie as GP
        return GP.przelicz(pcm, z, do)


def zapisz(p, pcm):
    tmp = p + '.tmp'
    with wave.open(tmp, 'wb') as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(RATE)
        w.writeframes(array.array('h', pcm).tobytes())
    os.replace(tmp, p)


def mowa_s(pcm, sr):
    """Długość od pierwszego do ostatniego głośnego fragmentu (bez ciszy na brzegach)."""
    if not pcm:
        return 0.0
    peak = max(abs(x) for x in pcm)
    thr = max(300, peak // 30)
    loud = [i for i, x in enumerate(pcm) if abs(x) > thr]
    return (loud[-1] - loud[0]) / sr if loud else 0.0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--praca', default=os.path.join(LEAF, 'work-pl-ui'))
    ap.add_argument('--osm2leaf', default=os.path.join(LEAF, 'OSM2Leaf'))
    ap.add_argument('--tsv')
    ap.add_argument('--ha-storage', default='/mnt/z/.storage/core.config_entries')
    ap.add_argument('--model', default='gemini-3.1-flash-tts-preview')
    ap.add_argument('--glos', default='Callirrhoe')
    ap.add_argument('--styl', default='nawigacja-pl', help='nazwa stylu z glos_gemini.py albo własna treść polecenia')
    ap.add_argument('--watki', type=int, default=4)
    ap.add_argument('--tylko', help='tylko te klipy, np. 264,187')
    ap.add_argument('--nadpisz', action='store_true')
    ap.add_argument('--zastosuj', action='store_true', help='skopiuj gotowe nagrania do wavs/ dla kreatora')
    a = ap.parse_args()
    sys.path.insert(0, os.path.join(a.osm2leaf, 'tools'))
    import gid_voice as G

    tsv = a.tsv or os.path.join(a.osm2leaf, 'skins', 'polish-ui', 'voice-pl.tsv')
    rows = G.load_tsv(tsv)
    poprawki = os.path.join(TU, '..', 'zasoby', 'teksty', 'lektor-poprawki.tsv')
    if os.path.exists(poprawki):
        for k, (e, p) in G.load_tsv(poprawki).items():
            if p:
                rows[k] = (rows.get(k, (e, ''))[0], p)
    teksty = {k: p for k, (_, p) in sorted(rows.items()) if p}
    wy = os.path.join(a.praca, 'wavs-gemini')
    os.makedirs(wy, exist_ok=True)

    if a.zastosuj:
        brak = [k for k in teksty if not os.path.exists(os.path.join(wy, '%03d.wav' % k))]
        if brak:
            sys.exit('brakuje %d nagrań (%s...) - uruchom najpierw bez --zastosuj' % (len(brak), brak[:8]))
        wavs, kopia = os.path.join(a.praca, 'wavs'), os.path.join(a.praca, 'wavs-piper')
        if os.path.isdir(wavs) and not os.path.exists(kopia):
            shutil.move(wavs, kopia)
            print('nagrania Pipera -> %s' % kopia)
        os.makedirs(wavs, exist_ok=True)
        for k in teksty:
            shutil.copy2(os.path.join(wy, '%03d.wav' % k), os.path.join(wavs, '%03d.wav' % k))
        import hashlib
        json.dump({str(k): hashlib.sha1(t.encode('utf-8')).hexdigest()[:12] for k, t in teksty.items()},
                  open(os.path.join(wavs, 'teksty.json'), 'w', encoding='utf-8'), indent=0)
        print('%d nagrań Gemini w %s - następna budowa karty z polskim lektorem ich użyje' % (len(teksty), wavs))
        return

    styl = dict(GG.STYLE).get(a.styl, a.styl)
    auth = GG.klucz_cloud(a)
    zadania = [k for k in teksty if a.nadpisz or not os.path.exists(os.path.join(wy, '%03d.wav' % k))]
    if a.tylko:
        chce = {int(x) for x in a.tylko.split(',')}
        zadania = [k for k in teksty if k in chce]
    print('%d klipów do nagrania (%d już jest), głos %s, styl %s, model %s'
          % (len(zadania), len(teksty) - len(zadania), a.glos, a.styl, a.model))
    raport_p = os.path.join(wy, 'raport.txt')
    raport = {}
    if os.path.exists(raport_p):
        for line in open(raport_p, encoding='utf-8'):
            if line[:3].isdigit():
                raport[int(line[:3])] = line.rstrip('\n')
    lock = threading.Lock()
    zrobione = [0]
    t0 = time.monotonic()
    stop = threading.Event()

    def jeden(k):
        if stop.is_set():
            return
        tekst = teksty[k]
        exp = oczekiwane_s(tekst)
        najlepsze = None
        for proba in range(3):
            pcm, sr = GG.mow_cloud(auth, a.model, a.glos, styl, tekst, rate=RATE)
            d = mowa_s(pcm, sr)
            ocena = abs(d - exp) / exp
            if najlepsze is None or ocena < najlepsze[0]:
                najlepsze = (ocena, pcm, sr, d)
            if 0.35 * exp <= d <= 2.2 * exp:       # długość pasuje do tekstu
                break
        ocena, pcm, sr, d = najlepsze
        zapisz(os.path.join(wy, '%03d.wav' % k), przelicz(pcm, sr, RATE))
        with lock:
            zrobione[0] += 1
            if not (0.35 * exp <= d <= 2.2 * exp):
                raport[k] = '%03d  %.2f s (spodziewane ok. %.2f s)  %s' % (k, d, exp, tekst)
            else:
                raport.pop(k, None)
            n = zrobione[0]
            if n % 10 == 0 or n == len(zadania):
                el = time.monotonic() - t0
                print('  %d/%d  (%.0f s, zostało ok. %.0f s)' % (n, len(zadania), el, el / n * (len(zadania) - n)))

    try:
        with cf.ThreadPoolExecutor(max_workers=a.watki) as ex:
            fut = {ex.submit(jeden, k): k for k in zadania}
            for f in cf.as_completed(fut):
                e = f.exception()
                if e:
                    print('  #%03d: %s' % (fut[f], e))
                    if isinstance(e, GG.Limit) or 'HTTP 403' in str(e) or 'HTTP 401' in str(e):
                        stop.set()
    except KeyboardInterrupt:
        stop.set()
        print('przerwane - zrobione nagrania zostają, uruchom ponownie, żeby dokończyć')
    with open(raport_p, 'w', encoding='utf-8') as f:
        f.write('# klipy, których długość odstaje od tekstu - do odsłuchania (nr, długość mowy, tekst)\n')
        for k in sorted(raport):
            f.write(raport[k] + '\n')
    gotowe = sum(os.path.exists(os.path.join(wy, '%03d.wav' % k)) for k in teksty)
    print('gotowe %d/%d w %s; do odsłuchania: %d (raport.txt)' % (gotowe, len(teksty), wy, len(raport)))
    if gotowe == len(teksty):
        print('wszystko jest - teraz: lektor_gemini.py --zastosuj')


if __name__ == '__main__':
    main()
