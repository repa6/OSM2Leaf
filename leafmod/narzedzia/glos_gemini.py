#!/usr/bin/env python3
"""glos_gemini.py - komunikaty lektora z Gemini TTS (Gemini API, plan darmowy), do odsłuchu.

Styl głosu idzie osobno od tekstu. Wpisany przed tekstem (tak robi HA, tts.google_ai_tts) model czyta
go na głos - sprawdzone rozpoznawaniem mowy 24.12.2026. Instrukcji systemowej gemini-3.8-flash-tts nie
przyjmuje ("Developer instruction is not enabled for this model").

Dwie drogi (--api):
  gemini (domyślnie) - Gemini API, styl w parts[].speech_metadata.style. Plan darmowy: ok. 10 zapytań
         na dobę (reset o północy czasu pacyficznego, 9:00 w Polsce) - wystarczy na próby, nie na lektora.
         Klucz: GEMINI_API_KEY albo z konfiguracji HA (integracja Google Generative AI).
  cloud  - Cloud Text-to-Speech, styl w input.prompt (jak w konsoli Google Cloud). Płatne (bez darmowego
         limitu dla Gemini-TTS), ale bez dziennego limitu na poziomie prób; cały lektor to grosze.
         Klucz: CLOUD_TTS_KEY (klucz API z Google Cloud z włączonym Text-to-Speech) albo konto
         serwisowe z integracji Google Cloud w HA (wymaga: pip install google-auth).
Klucz nie jest nigdzie wypisywany ani zapisywany.

Już zrobione nagrania są pomijane (--nadpisz robi je od nowa), więc po limicie wystarczy uruchomić
ponownie. Gdy API każe czekać dłużej niż 10 minut, skrypt kończy i pisze stronę z tym, co ma.

  glos_gemini.py [--api gemini|cloud] [--model gemini-3.8-flash-tts] [--glos Callirrhoe ...]
                 [--styl kontroler ...] [--podejscia 1] [--tekst "..." ...] [--nadpisz] [-o KATALOG]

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


class Limit(Exception):
    pass


def klucz_cloud(a):
    """(rodzaj, wartość): ('key', klucz API) albo ('bearer', token z konta serwisowego z HA)."""
    k = os.environ.get('CLOUD_TTS_KEY')
    if k:
        return 'key', k
    try:
        d = json.load(open(a.ha_storage, encoding='utf-8'))
    except OSError as e:
        sys.exit('brak CLOUD_TTS_KEY i nie da się czytać %s (%s)' % (a.ha_storage, e.strerror))
    info = None

    def szukaj(x):
        nonlocal info
        if isinstance(x, dict):
            if x.get('type') == 'service_account' and x.get('private_key'):
                info = x
                return
            for v in x.values():
                szukaj(v)
        elif isinstance(x, str) and '"private_key"' in x and info is None:
            try:
                szukaj(json.loads(x))
            except ValueError:
                pass
    for e in d.get('data', {}).get('entries', []):
        if e.get('domain') == 'google_cloud':
            szukaj(e.get('data', {}))
    if not info:
        sys.exit('w konfiguracji HA nie ma konta serwisowego Google Cloud - podaj CLOUD_TTS_KEY')
    try:
        from google.oauth2 import service_account
        import google.auth.transport.requests
    except ImportError as e:
        sys.exit('do konta serwisowego potrzebne google-auth i requests (brak: %s): '
                 'uv pip install --python %s google-auth requests (albo podaj CLOUD_TTS_KEY)' % (e.name, sys.executable))
    cr = service_account.Credentials.from_service_account_info(
        info, scopes=['https://www.googleapis.com/auth/cloud-platform'])
    cr.refresh(google.auth.transport.requests.Request())
    return 'bearer', cr.token


def zapytanie(req, opis):
    for proba in range(6):
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            txt = e.read().decode('utf-8', 'replace')
            if e.code == 429 and proba < 5:
                czekaj = 30
                try:
                    for det in json.loads(txt)['error'].get('details', []):
                        if 'retryDelay' in det:
                            czekaj = int(float(det['retryDelay'].rstrip('s'))) + 2
                except Exception:   # noqa: BLE001
                    pass
                if czekaj > 600:
                    raise Limit('limit %s wyczerpany, API każe czekać %d min' % (opis, czekaj // 60))
                print('    limit zapytań, czekam %d s' % czekaj)
                time.sleep(czekaj)
                continue
            raise RuntimeError('HTTP %d: %s' % (e.code, txt[:300]))
    raise Limit('limit zapytań nie odpuścił')


def mow_cloud(auth, model, glos, styl, tekst, rate=24000):
    body = {'audioConfig': {'audioEncoding': 'LINEAR16', 'sampleRateHertz': rate},
            'input': {'text': tekst}, 'voice': {'languageCode': 'pl-PL', 'modelName': model, 'name': glos}}
    if styl:
        body['input']['prompt'] = styl
    url = 'https://texttospeech.googleapis.com/v1/text:synthesize'
    h = {'Content-Type': 'application/json'}
    if auth[0] == 'key':
        h['x-goog-api-key'] = auth[1]
    else:
        h['Authorization'] = 'Bearer ' + auth[1]
    j = zapytanie(urllib.request.Request(url, data=json.dumps(body).encode(), method='POST', headers=h), 'Cloud TTS')
    import array
    import io
    b = base64.b64decode(j['audioContent'])
    if b[:4] == b'RIFF':
        with wave.open(io.BytesIO(b)) as w:
            return list(array.array('h', w.readframes(w.getnframes()))), w.getframerate()
    return list(array.array('h', b[:len(b) // 2 * 2])), rate


def mow(key, model, glos, styl, tekst):
    part = {'text': tekst}
    if styl:
        part['speech_metadata'] = {'style': styl}
    body = {'contents': [{'parts': [part]}],
            'generationConfig': {'responseModalities': ['AUDIO'],
                                 'speechConfig': {'voiceConfig': {'prebuiltVoiceConfig': {'voiceName': glos}}}}}
    req = urllib.request.Request(API % model, data=json.dumps(body).encode(), method='POST',
                                 headers={'Content-Type': 'application/json', 'x-goog-api-key': key})
    j = zapytanie(req, 'Gemini API (plan darmowy ok. 10 zapytań na dobę, reset o 9:00 czasu polskiego)')
    part = j['candidates'][0]['content']['parts'][0]['inlineData']
    rate = 24000
    for x in part.get('mimeType', '').split(';'):
        if x.strip().startswith('rate='):
            rate = int(x.split('=')[1])
    import array
    return list(array.array('h', base64.b64decode(part['data']))), rate


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--praca', default=os.path.join(LEAF, 'work-pl-ui'))
    ap.add_argument('--osm2leaf', default=os.path.join(LEAF, 'OSM2Leaf'))
    ap.add_argument('--gid')
    ap.add_argument('--ha-storage', default='/mnt/z/.storage/core.config_entries')
    ap.add_argument('--api', choices=('gemini', 'cloud'), default='gemini')
    ap.add_argument('--model', help='domyślnie gemini-3.8-flash-tts (gemini) albo gemini-3.1-flash-tts-preview (cloud)')
    ap.add_argument('--styl', action='append', help='tylko te style: ' + ', '.join(x for x, _ in STYLE))
    ap.add_argument('--nadpisz', action='store_true', help='zrób od nowa także nagrania, które już są')
    ap.add_argument('--glos', action='append', help='głos Gemini (domyślnie Callirrhoe i Sulafat)')
    ap.add_argument('--tekst', action='append')
    ap.add_argument('--podejscia', type=int, default=1)
    ap.add_argument('-o', '--wynik', default='/mnt/c/Users/wbiel/Downloads/navi leaf/glos/gemini')
    a = ap.parse_args()
    sys.path.insert(0, os.path.join(a.osm2leaf, 'tools'))
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import gid_voice as G
    import glos_porownanie as GP
    a.model = a.model or ('gemini-3.1-flash-tts-preview' if a.api == 'cloud' else 'gemini-3.8-flash-tts')
    if a.api == 'cloud':
        auth = klucz_cloud(a)
        synteza = lambda g_, s_, t_: mow_cloud(auth, a.model, g_, s_, t_)   # noqa: E731
    else:
        key = klucz(a)
        synteza = lambda g_, s_, t_: mow(key, a.model, g_, s_, t_)   # noqa: E731
    style = [x for x in STYLE if not a.styl or x[0] in a.styl]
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
    stop = None
    pref = '' if a.api == 'gemini' else 'cloud-'
    for ti, tekst in enumerate(teksty, 1):
        wiersze.append(('#', tekst))
        for glos in glosy:
            for sid, styl in style:
                for n in range(a.podejscia):
                    base = '%sk%d-%s-%s-%d' % (pref, ti, glos.lower(), sid, n + 1)
                    sur = os.path.join(a.wynik, base + '-surowy.wav')
                    if os.path.exists(sur) and os.path.exists(os.path.join(a.wynik, base + '-radio.wav')) and not a.nadpisz:
                        pcm, sr = GP.czytaj_wav(sur)
                        wiersze.append(('%s · %s%s' % (glos, sid, ' · %d' % (n + 1) if a.podejscia > 1 else ''),
                                        styl or '(bez instrukcji)', base + '-surowy.wav', base + '-radio.wav',
                                        '%.2f s' % (len(pcm) / sr)))
                        continue
                    if stop:
                        wiersze.append(('%s · %s' % (glos, sid), styl or '(bez instrukcji)', None, None, 'jeszcze nie zrobione'))
                        continue
                    print('%s' % base)
                    try:
                        pcm, sr = synteza(glos, styl, tekst)
                    except Limit as e:
                        stop = str(e)
                        print('STOP: %s - uruchom ponownie później, zrobione nagrania zostaną pominięte' % stop)
                        wiersze.append(('%s · %s' % (glos, sid), styl or '(bez instrukcji)', None, None, 'jeszcze nie zrobione'))
                        continue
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
    open(os.path.join(a.wynik, 'index.html' if a.api == 'gemini' else 'cloud.html'), 'w', encoding='utf-8').write(
        STRONA % (html.escape('%s, %s' % (a.model, 'Gemini API' if a.api == 'gemini' else 'Cloud TTS')), t))
    print('-> %s' % os.path.join(a.wynik, 'index.html' if a.api == 'gemini' else 'cloud.html'))


STRONA = '''<!DOCTYPE html><html lang="pl"><head><meta charset="utf-8"><title>Gemini TTS - komunikaty</title>
<style>body{font:14px system-ui,sans-serif;background:#11151a;color:#dde3ea;margin:16px}
table{border-collapse:collapse}td,th{padding:6px 10px;border-bottom:1px solid #26303a;text-align:left;vertical-align:top}
th[colspan]{padding-top:18px;font-size:16px}.o{color:#8b98a5;max-width:420px}audio{height:32px;width:240px}</style></head><body>
<h2>Gemini TTS (%s), styl osobno od tekstu</h2>
<table><tr><th>głos · styl</th><th>instrukcja</th><th>surowy (24 kHz)</th><th>jak w radiu</th><th>czas</th></tr>%s</table>
</body></html>'''

if __name__ == '__main__':
    main()
