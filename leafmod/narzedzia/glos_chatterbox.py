#!/usr/bin/env python3
"""glos_chatterbox.py - jeden komunikat lektora z Chatterbox Multilingual (Resemble AI, MIT), do odsłuchu.

Jak glos_porownanie.py, tylko silnikiem Chatterbox: dla klipu (domyślnie #264 "Fotoradar")
kilka ustawień po 3 podejścia (model losuje), każde surowo (24 kHz) i "jak w radiu" (22 050 Hz,
przycięcie, głośność i limiter jak w kreatorze, 4-bit ADPCM tam i z powrotem).

Głos: bez --probka wbudowany głos modelu; --probka PLIK.wav (5-15 s czystej polskiej mowy, jedna
osoba, bez muzyki) klonuje ten głos - np. Twoje nagranie. --probka piper:gosia robi próbkę głosem
Pipera (gosia jest kobiecym głosem; model z glos_porownanie.py, venv ~/leaf/glos-venv). Można
podać kilka --probka.

Chatterbox przy krótkich tekstach potrafi coś dopowiedzieć po końcu zdania. Wersja "przycięta"
kończy nagranie na pierwszej dłuższej ciszy po spodziewanej długości tekstu; "jak w radiu" jest
robione z przyciętej. --model v3 (domyślnie) ma według Resemble AI mniej takich dopowiedzeń.
Chatterbox dokłada do każdego nagrania niesłyszalny znak wodny (PerTh).

  glos_chatterbox.py [--klip 264] [--tekst "..."] [--probka nagranie.wav|piper:gosia] [--model v3]
                     [--podejscia 3] [-o KATALOG]

Wymaga osobnego venv z chatterbox-tts (torch z CUDA, kilka GB) - zobacz docs/pl/kreator.md.
Model (ok. 3 GB) pobiera się raz z huggingface.co do ~/.cache/huggingface.
"""
import argparse
import html
import os
import sys
import time
import wave

LEAF = os.path.expanduser('~/leaf')
# (nazwa, opis, exaggeration, cfg_weight, temperature)
WARIANTY = [
    ('domyslne', 'ekspresja 0.5, cfg 0.5, temp. 0.8 (domyślne)', 0.5, 0.5, 0.8),
    ('spokojnie', 'ekspresja 0.3, cfg 0.5, temp. 0.6', 0.3, 0.5, 0.6),
    ('wyrazniej', 'ekspresja 0.7, cfg 0.3 (wolniej, wyraźniej)', 0.7, 0.3, 0.8),
    ('cfg0', 'ekspresja 0.5, cfg 0 (mniej obcego akcentu z próbki)', 0.5, 0.0, 0.8),
]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--praca', default=os.path.join(LEAF, 'work-pl-ui'))
    ap.add_argument('--osm2leaf', default=os.path.join(LEAF, 'OSM2Leaf'))
    ap.add_argument('--tsv')
    ap.add_argument('--gid', help='fabryczne SBE00000.GID (domyślnie z --praca albo z karty pod /mnt/f)')
    ap.add_argument('--klip', type=int, default=264)
    ap.add_argument('--tekst')
    ap.add_argument('--probka', action='append', default=[], help='wav z głosem do sklonowania (można kilka)')
    ap.add_argument('--podejscia', type=int, default=3)
    ap.add_argument('--model', default='v3', help='v3 (domyślnie, gdy pakiet go obsługuje) albo v2')
    ap.add_argument('--cpu', action='store_true', help='bez GPU (bardzo wolno)')
    ap.add_argument('-o', '--wynik', default='/mnt/c/Users/wbiel/Downloads/navi leaf/glos/chatterbox')
    a = ap.parse_args()
    sys.path.insert(0, os.path.join(a.osm2leaf, 'tools'))
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import gid_voice as G
    import glos_porownanie as GP
    try:
        import torch
        import torchaudio  # noqa: F401
        from chatterbox.mtl_tts import ChatterboxMultilingualTTS
    except ImportError as e:
        sys.exit('brak chatterbox-tts (%s): uruchom pythonem z venv Chatterboxa' % e)
    dev = 'cpu' if a.cpu or not torch.cuda.is_available() else 'cuda'
    if dev == 'cpu' and not a.cpu:
        print('UWAGA: torch nie widzi GPU (CUDA) - liczę na CPU, będzie wolno')

    tsv = a.tsv or os.path.join(a.osm2leaf, 'skins', 'polish-ui', 'voice-pl.tsv')
    rows = G.load_tsv(tsv)
    en_txt, pl_txt = rows.get(a.klip, ('', ''))
    tekst = a.tekst or pl_txt
    if not tekst:
        sys.exit('klip #%d nie ma polskiego tekstu w %s - podaj --tekst' % (a.klip, tsv))
    gid = a.gid or os.path.join(a.praca, 'SBE00000.GID')
    if not a.gid and not os.path.exists(gid) and os.path.exists('/mnt/f/SPEECH/BE/GID/SBE00000.GID'):
        gid = '/mnt/f/SPEECH/BE/GID/SBE00000.GID'
    g = G.Gid(open(gid, 'rb').read())
    want = [k for k, (_, pl) in rows.items() if pl and g.snd[k][0][1] == 2]
    ref = sorted(G.level(g.pcm(k)) for k in want)
    cel = ref[len(ref) // 2]
    peaks = sorted(max(abs(x) for x in g.pcm(k)) for k in want)
    cap = peaks[len(peaks) // 2]

    try:
        import librosa
        import numpy as np

        def do22(pcm, sr):
            if sr == G.RATE:
                return pcm
            y = librosa.resample(np.asarray(pcm, dtype=np.float32), orig_sr=sr, target_sr=G.RATE)
            return [max(-32768, min(32767, int(x))) for x in y]
    except ImportError:
        def do22(pcm, sr):
            return GP.przelicz(pcm, sr, G.RATE)

    def jak_radio(pcm, sr):
        pcm = G.trim(do22(pcm, sr))
        f = cel / (G.level(pcm) or 1.0)
        return G.adpcm_decode(G.adpcm_encode(G.limit([x * f for x in pcm], cap)))

    os.makedirs(a.wynik, exist_ok=True)

    def zapisz(nazwa, pcm, sr):
        import array
        with wave.open(os.path.join(a.wynik, nazwa), 'wb') as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
            w.writeframes(array.array('h', pcm).tobytes())
        return nazwa

    wiersze = [('oryginał (EN, z karty)', en_txt, None, zapisz('oryginal-en.wav', g.pcm(a.klip), G.RATE), '')]
    obecny = os.path.join(a.praca, 'wavs', '%03d.wav' % a.klip)
    if os.path.exists(obecny) and not a.tekst:
        pcm, sr = GP.czytaj_wav(obecny)
        wiersze.append(('obecny klip z kreatora (Piper gosia)', pl_txt, zapisz('obecny-surowy.wav', pcm, sr),
                        zapisz('obecny-radio.wav', jak_radio(pcm, sr), G.RATE), ''))

    probki = []
    for p in a.probka:
        if p.startswith('piper:'):
            probki.append((p[6:], probka_piper(p[6:], a)))
        else:
            probki.append((os.path.splitext(os.path.basename(p))[0], p))

    print('ładuję Chatterbox Multilingual %s (%s)...' % (a.model, dev))
    t0 = time.monotonic()
    wersja = a.model
    try:
        m = ChatterboxMultilingualTTS.from_pretrained(device=dev, t3_model=a.model)
    except TypeError:
        wersja = 'v2'
        print('  ten pakiet chatterbox-tts zna tylko v2 (v3: pakiet z GitHuba, zobacz docs/pl/kreator.md)')
        m = ChatterboxMultilingualTTS.from_pretrained(device=dev)
    print('  gotowe w %.0f s (model %s)' % (time.monotonic() - t0, wersja))
    glosy = [('wbudowany', None)] + probki
    for gn, probka in glosy:
        for wid, opis, ex, cfg, temp in WARIANTY:
            if wid == 'cfg0' and probka is None:
                continue            # cfg 0 ma sens przy cudzej próbce
            for n in range(a.podejscia):
                torch.manual_seed(1000 + n)
                t0 = time.monotonic()
                kw = dict(language_id='pl', exaggeration=ex, cfg_weight=cfg, temperature=temp)
                if probka:
                    kw['audio_prompt_path'] = probka
                wav = m.generate(tekst, **kw)
                s = (time.monotonic() - t0)
                y = wav.squeeze(0).cpu().numpy()
                pcm = [max(-32768, min(32767, int(x * 32767))) for x in y]
                base = '%s-%s-%d' % (gn, wid, n + 1)
                ciety = przytnij(pcm, m.sr, tekst)
                zapisz(base + '-surowy-caly.wav', pcm, m.sr)
                wiersze.append(('%s · %s · %d' % (gn, wid, n + 1), opis, zapisz(base + '-surowy.wav', ciety, m.sr),
                                zapisz(base + '-radio.wav', jak_radio(ciety, m.sr), G.RATE),
                                '%s, %.1f s mowy (%.1f s bez przycięcia: %s-surowy-caly.wav), synteza %.1f s'
                                % (wersja, len(ciety) / m.sr, len(pcm) / m.sr, base, s)))
                print('  %s: %.1f s' % (base, s))

    t = ''.join('<tr><td>%s</td><td class="o">%s</td><td>%s</td><td>%s</td><td class="o">%s</td></tr>' % (
        html.escape(n), html.escape(o),
        '<audio controls preload="none" src="%s"></audio>' % s if s else '',
        '<audio controls preload="none" src="%s"></audio>' % r if r else '', html.escape(i)) for n, o, s, r, i in wiersze)
    open(os.path.join(a.wynik, 'index.html'), 'w', encoding='utf-8').write(GP.STRONA % (
        a.klip, html.escape(tekst), html.escape(en_txt), t))
    print('%d wersji -> %s' % (len(wiersze), os.path.join(a.wynik, 'index.html')))


def przytnij(pcm, sr, tekst, cisza_ms=160):
    """Koniec nagrania na pierwszej przerwie >= cisza_ms po ~85% spodziewanej długości tekstu
    (ok. 13 znaków/s), żeby odciąć to, co model dopowiada po zdaniu. Bez takiej przerwy - całość."""
    ramka = sr // 100                                          # 10 ms
    en = [max((abs(x) for x in pcm[i:i + ramka]), default=0) for i in range(0, len(pcm), ramka)]
    if not en:
        return pcm
    prog = max(400, max(en) // 25)
    glos = [e > prog for e in en]
    if not any(glos):
        return pcm
    start = glos.index(True)
    oczek = len(tekst.strip()) / 13.0 * 100                    # w ramkach
    i, n = start, len(glos)
    while i < n:
        if not glos[i]:
            j = i
            while j < n and not glos[j]:
                j += 1
            if j - i >= cisza_ms // 10 and (i - start) >= 0.85 * oczek:
                return pcm[:min(len(pcm), (i + 12) * ramka)]   # 120 ms wybrzmienia
            i = j
        else:
            i += 1
    return pcm


PROBKA_TEKST = ('Dzień dobry. Za chwilę ruszamy w drogę. Prowadzenie głosowe jest włączone, '
                'a trasa do celu została wyznaczona. Jedź ostrożnie i zachowaj bezpieczny odstęp.')


def probka_piper(glos, a):
    """Próbka referencyjna ~10 s głosem Pipera (model pobrany przez glos_porownanie.py)."""
    import glob
    import subprocess
    modele = glob.glob(os.path.join(a.praca, 'glosy', 'pl_PL-%s-*.onnx' % glos))
    if not modele:
        sys.exit('brak modelu Pipera %s w %s/glosy - uruchom najpierw glos_porownanie.py' % (glos, a.praca))
    py = os.path.join(LEAF, 'glos-venv', 'bin', 'python')
    out = os.path.join(a.wynik, 'probka-%s.wav' % glos)
    os.makedirs(a.wynik, exist_ok=True)
    kod = ('import wave,sys\nfrom piper_tts import PiperVoice\nv=PiperVoice.load(sys.argv[1])\n'
           'w=wave.open(sys.argv[2],"wb")\nv.synthesize_wav(sys.argv[3],w)\nw.close()')
    subprocess.run([py, '-c', kod, modele[0], out, PROBKA_TEKST], check=True)
    print('  próbka %s: %s' % (glos, out))
    return out


if __name__ == '__main__':
    main()
