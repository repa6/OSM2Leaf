#!/usr/bin/env python3
"""glos_gemini.py - komunikaty lektora z Gemini TTS (Gemini API, plan darmowy), do odsłuchu.

Styl głosu idzie w instrukcji systemowej, osobno od tekstu. Wpisany przed tekstem (tak robi HA,
tts.google_ai_tts) model czyta go na głos - sprawdzone rozpoznawaniem mowy 24.12.2026.

Klucz: zmienna GEMINI_API_KEY albo plik konfiguracji HA (--ha-storage, domyślnie
/mnt/z/.storage/core.config_entries: klucz integracji Google Generative AI). Klucz nie jest nigdzie
wypisywany ani zapisywany.

  glos_gemini.py [--model gemini-3.8-flash-tts] [--glos Callirrhoe --glos Sulafat] [--podejscia 1]
                 [--tekst "..." ...] [-o KATALOG]

Wynik: KATALOG/index.html - każdy komunikat w każdym głosie i stylu, surowo (24 kHz) i "jak w radiu"
(22 050 Hz, głośność i limiter jak w kreatorze, 4-bit ADPCM), z czasem trwania.
"""
import argparse
import base64
import html
import json
import os
import sys
import time
import urllib.error
import urllib.request
import wave

LEAF = os.path.expanduser('~/leaf')
API = 'https://generativelanguage.googleapis.com/v1beta/models/%s:generateContent'
TEKSTY = ['Za 200 metrów fotoradar.', 'Za 300 metrów skręć w lewo.', 'Łączenie z Open Carwings.']
STYLE = [
    ('brak', None),
    ('kontroler', 'Przeczytaj głębokim, miłym głosem. Spokojnie, ale stanowczo, jak kontroler lotów.'),
    ('nawigacja-pl', 'Jesteś głosem nawigacji samochodowej. Mów niskim, ciepłym, przyjemnym głosem, spokojnie '
                     'i pewnie, ale żwawo: w normalnym tempie rozmowy, bez pauz między słowami i bez przeciągania '
                     'samogłosek. Przeczytaj dokładnie podany tekst i nic więcej.'),
    ('nawigacja-en', 'You are the voice of a car navigation system. Speak Polish in a low, warm, pleasant voice. '
                     'Calm and confident but brisk: natural conversational speed, no pauses between words, no '
                     'drawn-out vowels, finish each prompt crisply. Read exactly the given text and nothing else.'),
]


def klucz(a):
    k = os.environ.get('GEMINI_API_KEY')
    if k:
        return k
    try:
        d = json.load(open(a.ha_storage, encoding='utf-8'))
    except OSError as e:
        sys.exit('brak GEMINI_API_KEY i nie da się czytać %s (%s) - podmontuj dysk HA: '
                 'sudo mkdir -p /mnt/z && sudo mount -t drvfs Z: /mnt/z' % (a.ha_storage, e.strerror))
    for e in d.get('data', {}).get('entries', []):
        if e.get('domain') == 'google_generative_ai_conversation' and e.get('data', {}).get('api_key'):
            return e['data']['api_key']
    sys.exit('w %s nie ma klucza integracji Google Generative AI' % a.ha_storage)


def mow(key, model, glos, styl, tekst):
    body = {'contents': [{'parts': [{'text': tekst}]}],
            'generationConfig': {'responseModalities': ['AUDIO'],
                                 'speechConfig': {'voiceConfig': {'prebuiltVoiceConfig': {'voiceName': glos}}}}}
    if styl:
        body['systemInstruction'] = {'parts': [{'text': styl}]}
    req = urllib.request.Request(API % model, data=json.dumps(body).encode(), method='POST',
                                 headers={'Content-Type': 'application/json', 'x-goog-api-key': key})
    for proba in range(6):
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                j = json.load(r)
            part = j['candidates'][0]['content']['parts'][0]['inlineData']
            rate = 24000
            for x in part.get('mimeType', '').split(';'):
                if x.strip().startswith('rate='):
                    rate = int(x.split('=')[1])
            import array
            return list(array.array('h', base64.b64decode(part['data']))), rate
        except urllib.error.HTTPError as e:
            txt = e.read().decode('utf-8', 'replace')
            if e.code == 429 and proba < 5:          # limit planu darmowego: czekaj, ile każe API
                czekaj = 30
                try:
                    for det in json.loads(txt)['error'].get('details', []):
                        if 'retryDelay' in det:
                            czekaj = int(float(det['retryDelay'].rstrip('s'))) + 2
                except Exception:   # noqa: BLE001
                    pass
                print('    limit zapytań, czekam %d s' % czekaj)
                time.sleep(czekaj)
                continue
            raise RuntimeError('HTTP %d: %s' % (e.code, txt[:300]))
    raise RuntimeError('limit zapytań nie odpuścił')


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--praca', default=os.path.join(LEAF, 'work-pl-ui'))
    ap.add_argument('--osm2leaf', default=os.path.join(LEAF, 'OSM2Leaf'))
    ap.add_argument('--gid')
    ap.add_argument('--ha-storage', default='/mnt/z/.storage/core.config_entries')
    ap.add_argument('--model', default='gemini-3.8-flash-tts')
    ap.add_argument('--glos', action='append', help='głos Gemini (domyślnie Callirrhoe i Sulafat)')
    ap.add_argument('--tekst', action='append')
    ap.add_argument('--podejscia', type=int, default=1)
    ap.add_argument('-o', '--wynik', default='/mnt/c/Users/wbiel/Downloads/navi leaf/glos/gemini')
    a = ap.parse_args()
    sys.path.insert(0, os.path.join(a.osm2leaf, 'tools'))
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import gid_voice as G
    import glos_porownanie as GP
    key = klucz(a)
    glosy = a.glos or ['Callirrhoe', 'Sulafat']
    teksty = a.tekst or TEKSTY

    gid = a.gid or os.path.join(a.praca, 'SBE00000.GID')
    if not a.gid and not os.path.exists(gid) and os.path.exists('/mnt/f/SPEECH/BE/GID/SBE00000.GID'):
        gid = '/mnt/f/SPEECH/BE/GID/SBE00000.GID'
    g = G.Gid(open(gid, 'rb').read())
    rows = G.load_tsv(os.path.join(a.osm2leaf, 'skins', 'polish-ui', 'voice-pl.tsv'))
    want = [k for k, (_, pl) in rows.items() if pl and g.snd[k][0][1] == 2]
    ref = sorted(G.level(g.pcm(k)) for k in want)
    cel = ref[len(ref) // 2]
    peaks = sorted(max(abs(x) for x in g.pcm(k)) for k in want)
    cap = peaks[len(peaks) // 2]

    def jak_radio(pcm, sr):
        pcm = G.trim(GP.przelicz(pcm, sr, G.RATE))
        f = cel / (G.level(pcm) or 1.0)
        return G.adpcm_decode(G.adpcm_encode(G.limit([x * f for x in pcm], cap)))

    os.makedirs(a.wynik, exist_ok=True)

    def zapisz(nazwa, pcm, sr):
        import array
        with wave.open(os.path.join(a.wynik, nazwa), 'wb') as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
            w.writeframes(array.array('h', pcm).tobytes())
        return nazwa

    wiersze = []
    for ti, tekst in enumerate(teksty, 1):
        wiersze.append(('#', tekst))
        for glos in glosy:
            for sid, styl in STYLE:
                for n in range(a.podejscia):
                    base = 'k%d-%s-%s-%d' % (ti, glos.lower(), sid, n + 1)
                    print('%s' % base)
                    try:
                        pcm, sr = mow(key, a.model, glos, styl, tekst)
                    except Exception as e:   # noqa: BLE001
                        print('  błąd: %s' % e)
                        wiersze.append(('%s · %s' % (glos, sid), styl or '(bez instrukcji)', None, None, 'błąd: %s' % e))
                        continue
                    wiersze.append(('%s · %s%s' % (glos, sid, ' · %d' % (n + 1) if a.podejscia > 1 else ''),
                                    styl or '(bez instrukcji)', zapisz(base + '-surowy.wav', pcm, sr),
                                    zapisz(base + '-radio.wav', jak_radio(pcm, sr), G.RATE),
                                    '%.2f s' % (len(pcm) / sr)))
    t = ''
    for w in wiersze:
        if w[0] == '#':
            t += '<tr><th colspan="5">„%s”</th></tr>' % html.escape(w[1])
            continue
        n, o, s, r, i = w
        t += '<tr><td>%s</td><td class="o">%s</td><td>%s</td><td>%s</td><td class="o">%s</td></tr>' % (
            html.escape(n), html.escape(o), '<audio controls preload="none" src="%s"></audio>' % s if s else '',
            '<audio controls preload="none" src="%s"></audio>' % r if r else '', html.escape(i))
    open(os.path.join(a.wynik, 'index.html'), 'w', encoding='utf-8').write(STRONA % (html.escape(a.model), t))
    print('-> %s' % os.path.join(a.wynik, 'index.html'))


STRONA = '''<!DOCTYPE html><html lang="pl"><head><meta charset="utf-8"><title>Gemini TTS - komunikaty</title>
<style>body{font:14px system-ui,sans-serif;background:#11151a;color:#dde3ea;margin:16px}
table{border-collapse:collapse}td,th{padding:6px 10px;border-bottom:1px solid #26303a;text-align:left;vertical-align:top}
th[colspan]{padding-top:18px;font-size:16px}.o{color:#8b98a5;max-width:420px}audio{height:32px;width:240px}</style></head><body>
<h2>Gemini TTS (%s), styl w instrukcji systemowej</h2>
<table><tr><th>głos · styl</th><th>instrukcja</th><th>surowy (24 kHz)</th><th>jak w radiu</th><th>czas</th></tr>%s</table>
</body></html>'''

if __name__ == '__main__':
    main()
