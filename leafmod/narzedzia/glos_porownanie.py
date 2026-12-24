#!/usr/bin/env python3
"""glos_porownanie.py - jeden komunikat lektora w kilku polskich głosach Pipera, do odsłuchu.

Dla wybranego klipu (domyślnie #264 "Fotoradar", komunikat 43) syntezuje tekst z TSV wszystkimi
polskimi głosami Pipera i kilkoma ustawieniami, każdy w dwóch wersjach:
  surowy     - prosto z Pipera,
  jak w radiu - 22 050 Hz, przycięcie ciszy, głośność i limiter jak w kreatorze, 4-bit ADPCM
                tam i z powrotem (OSM2Leaf gid_voice.py), czyli to, co zagra nawigacja.
Do porównania: oryginał angielski z karty i obecny klip z kreatora (wavs/NNN.wav), jeśli jest.
Wynik: KATALOG/index.html (otwórz w Windows) i pliki wav.

  glos_porownanie.py [--klip 264] [--tekst "..."] [--glosy gosia,darkman] [--cuda] [-o KATALOG]

Głosy pobiera raz do --praca/glosy (huggingface.co, rhasspy/piper-voices). --cuda: onnxruntime-gpu
(pip install onnxruntime-gpu w venv), przy jednym zdaniu nie ma to znaczenia.
"""
import argparse
import html
import math
import os
import sys
import time
import urllib.request
import wave

LEAF = os.path.expanduser('~/leaf')
HF = 'https://huggingface.co/rhasspy/piper-voices/resolve/main/pl/pl_PL/'
GLOSY = [('bass', 'high'), ('darkman', 'medium'), ('gosia', 'medium'), ('mc_speech', 'medium'), ('mls_6892', 'low')]
# (nazwa, opis, length_scale, noise_scale, noise_w_scale); None = wartość z modelu
WARIANTY = [
    ('model', 'ustawienia modelu', None, None, None),
    ('kreator', 'jak teraz w kreatorze (tempo 0.95)', 0.95, None, None),
    ('wolniej', 'tempo 1.10', 1.10, None, None),
    ('ekspresja', 'więcej zmienności (noise 0.85, rytm 1.0)', None, 0.85, 1.0),
    ('spokojnie', 'mniej zmienności (noise 0.40, rytm 0.50)', None, 0.40, 0.50),
    ('model-b', 'ustawienia modelu, drugie podejście', None, None, None),
    ('model-c', 'ustawienia modelu, trzecie podejście', None, None, None),
]


JAKOSCI = ['high', 'medium', 'low', 'x_low']


def lista_glosow():
    """Aktualne polskie głosy z huggingface (najlepsza jakość każdego); przy błędzie lista stała."""
    import json
    try:
        def tree(p):
            with urllib.request.urlopen('https://huggingface.co/api/models/rhasspy/piper-voices/tree/main/' + p,
                                        timeout=20) as r:
                return json.load(r)
        out = []
        for d in tree('pl/pl_PL'):
            if d.get('type') != 'directory':
                continue
            glos = d['path'].rsplit('/', 1)[1]
            jak = [x['path'].rsplit('/', 1)[1] for x in tree(d['path']) if x.get('type') == 'directory']
            jak = sorted((j for j in jak if j in JAKOSCI), key=JAKOSCI.index)
            if jak:
                out.append((glos, jak[0]))
        if out:
            return out
    except Exception as e:   # noqa: BLE001
        print('  lista głosów z huggingface niedostępna (%s) - lista stała' % e)
    return GLOSY


def pobierz(glos, jakosc, katalog):
    nazwa = 'pl_PL-%s-%s.onnx' % (glos, jakosc)
    os.makedirs(katalog, exist_ok=True)
    for f in (nazwa, nazwa + '.json'):
        p = os.path.join(katalog, f)
        if not os.path.exists(p):
            print('  pobieram %s' % f)
            urllib.request.urlretrieve(HF + '%s/%s/%s' % (glos, jakosc, f), p + '.part')
            os.replace(p + '.part', p)
    return os.path.join(katalog, nazwa)


def czytaj_wav(p):
    with wave.open(p) as w:
        import array
        a = array.array('h', w.readframes(w.getnframes()))
        return list(a), w.getframerate()


def przelicz(pcm, z, do):
    """Zmiana częstotliwości próbkowania (okno Hanna na sinc, 32 próbki), wystarczy do odsłuchu."""
    if z == do:
        return pcm
    r = do / z
    fc = min(1.0, r)
    n = int(len(pcm) * r)
    out = []
    for i in range(n):
        x = i / r
        k0 = int(x)
        s = 0.0
        for k in range(k0 - 15, k0 + 17):
            if 0 <= k < len(pcm):
                t = x - k
                w = 0.5 + 0.5 * math.cos(math.pi * t / 16) if abs(t) < 16 else 0.0
                sinc = 1.0 if t == 0 else math.sin(math.pi * fc * t) / (math.pi * fc * t)
                s += pcm[k] * fc * sinc * w
        out.append(max(-32768, min(32767, int(s))))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--praca', default=os.path.join(LEAF, 'work-pl-ui'))
    ap.add_argument('--osm2leaf', default=os.path.join(LEAF, 'OSM2Leaf'))
    ap.add_argument('--tsv')
    ap.add_argument('--gid', help='fabryczne SBE00000.GID (domyślnie z --praca)')
    ap.add_argument('--klip', type=int, default=264)
    ap.add_argument('--tekst', help='inny tekst niż w TSV (do prób)')
    ap.add_argument('--glosy', help='lista nazw, np. gosia,darkman (domyślnie wszystkie)')
    ap.add_argument('--cuda', action='store_true')
    ap.add_argument('-o', '--wynik', default='/mnt/c/Users/wbiel/Downloads/navi leaf/glos/porownanie')
    a = ap.parse_args()
    sys.path.insert(0, os.path.join(a.osm2leaf, 'tools'))
    import gid_voice as G
    try:
        from piper_tts import PiperVoice, SynthesisConfig
    except ImportError:
        try:
            from piper import PiperVoice, SynthesisConfig
        except ImportError:
            sys.exit('brak piper-tts: uruchom pythonem z %s/venv albo: pip install piper-tts' % a.praca)

    tsv = a.tsv or os.path.join(a.osm2leaf, 'skins', 'polish-ui', 'voice-pl.tsv')
    rows = G.load_tsv(tsv)
    en_txt, pl_txt = rows.get(a.klip, ('', ''))
    tekst = a.tekst or pl_txt
    if not tekst:
        sys.exit('klip #%d nie ma polskiego tekstu w %s - podaj --tekst' % (a.klip, tsv))
    gid = a.gid or os.path.join(a.praca, 'SBE00000.GID')
    if not a.gid and not os.path.exists(gid) and os.path.exists('/mnt/f/SPEECH/BE/GID/SBE00000.GID'):
        gid = '/mnt/f/SPEECH/BE/GID/SBE00000.GID'        # karta w czytniku pod F:
    g = G.Gid(open(gid, 'rb').read())
    # poziom i limiter jak gid_voice.py build: mediana tłumaczonych klipów ADPCM z oryginału
    want = [k for k, (_, pl) in rows.items() if pl and g.snd[k][0][1] == 2]
    ref = sorted(G.level(g.pcm(k)) for k in want)
    cel = ref[len(ref) // 2]
    peaks = sorted(max(abs(x) for x in g.pcm(k)) for k in want)
    cap = peaks[len(peaks) // 2]

    def jak_radio(pcm, sr):
        pcm = G.trim(przelicz(pcm, sr, G.RATE))
        f = cel / (G.level(pcm) or 1.0)
        pcm = G.limit([x * f for x in pcm], cap)
        return G.adpcm_decode(G.adpcm_encode(pcm))

    os.makedirs(a.wynik, exist_ok=True)
    wiersze = []

    def zapisz(nazwa, pcm, sr):
        with wave.open(os.path.join(a.wynik, nazwa), 'wb') as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
            import array
            w.writeframes(array.array('h', pcm).tobytes())
        return nazwa

    # odniesienia
    zapisz('oryginal-en.wav', g.pcm(a.klip), G.RATE)
    wiersze.append(('oryginał (EN, z karty)', en_txt, None, 'oryginal-en.wav', ''))
    obecny = os.path.join(a.praca, 'wavs', '%03d.wav' % a.klip)
    if os.path.exists(obecny) and not a.tekst:
        pcm, sr = czytaj_wav(obecny)
        wiersze.append(('obecny klip z kreatora (gosia, 0.95)', pl_txt, zapisz('obecny-surowy.wav', pcm, sr),
                        zapisz('obecny-radio.wav', jak_radio(pcm, sr), G.RATE), ''))

    wybrane = [x for x in lista_glosow() if not a.glosy or x[0] in a.glosy.split(',')]
    print('głosy: ' + ', '.join('%s (%s)' % x for x in wybrane))
    for glos, jakosc in wybrane:
        print('%s (%s)' % (glos, jakosc))
        try:
            model = pobierz(glos, jakosc, os.path.join(a.praca, 'glosy'))
        except Exception as e:   # noqa: BLE001
            print('  pomijam %s: nie da się pobrać (%s)' % (glos, e))
            wiersze.append(('%s %s' % (glos, jakosc), 'nie udało się pobrać: %s' % e, None, None, ''))
            continue
        v = PiperVoice.load(model, use_cuda=a.cuda)
        sr = v.config.sample_rate
        for wid, opis, ls, ns, nw in WARIANTY:
            cfg = SynthesisConfig(length_scale=ls, noise_scale=ns, noise_w_scale=nw)
            p = os.path.join(a.wynik, '%s-%s-surowy.wav' % (glos, wid))
            t0 = time.monotonic()
            with wave.open(p, 'wb') as w:
                v.synthesize_wav(tekst, w, syn_config=cfg)
            ms = (time.monotonic() - t0) * 1000
            pcm, sr2 = czytaj_wav(p)
            r = zapisz('%s-%s-radio.wav' % (glos, wid), jak_radio(pcm, sr2), G.RATE)
            wiersze.append(('%s %s · %s' % (glos, jakosc, wid), opis, os.path.basename(p), r,
                            '%d Hz, synteza %.0f ms' % (sr2, ms)))

    t = ''.join('<tr><td>%s</td><td class="o">%s</td><td>%s</td><td>%s</td><td class="o">%s</td></tr>' % (
        html.escape(n), html.escape(o),
        '<audio controls preload="none" src="%s"></audio>' % s if s else '',
        '<audio controls preload="none" src="%s"></audio>' % r if r else '', html.escape(i)) for n, o, s, r, i in wiersze)
    open(os.path.join(a.wynik, 'index.html'), 'w', encoding='utf-8').write(STRONA % (
        a.klip, html.escape(tekst), html.escape(en_txt), t))
    print('%d wersji -> %s' % (len(wiersze), os.path.join(a.wynik, 'index.html')))


STRONA = '''<!DOCTYPE html><html lang="pl"><head><meta charset="utf-8"><title>Porównanie głosów</title>
<style>body{font:14px system-ui,sans-serif;background:#11151a;color:#dde3ea;margin:16px}
table{border-collapse:collapse}td,th{padding:6px 10px;border-bottom:1px solid #26303a;text-align:left}
.o{color:#8b98a5}audio{height:32px;width:260px}</style></head><body>
<h2>Klip #%d: „%s”</h2><p class="o">oryginał: %s</p>
<table><tr><th>głos · wariant</th><th>ustawienia</th><th>surowy</th><th>jak w radiu (22 kHz, ADPCM)</th><th></th></tr>%s</table>
</body></html>'''

if __name__ == '__main__':
    main()
