#!/usr/bin/env python3
"""lektor.py - paczki polskiego lektora nawigacji: wybór silnika i głosu, polecenie stylu, własne nagrania.

Nawigacja nie czyta tekstu: gra klipy (559 tłumaczonych z 688) sklejane według swojej tabeli. Paczka
lektora to folder ~/leaf/lektory/<nazwa>/ z nagraniami NNN.wav (22 050 Hz, mono, 16 bit), opisem
lektor.json i tekstami teksty.tsv. Kreator (łatka "Polski lektor") pozwala wybrać paczkę; brakujące
w niej klipy uzupełnia Piperem (gosia), więc paczka może podmieniać tylko część komunikatów.

Polecenia:
  silniki                               silniki i ich głosy
  probka   --silnik S --glos G [--styl X] [--tekst "..."]...
                                        kilka komunikatów do odsłuchu (glos/probki/index.html)
  nagraj   --silnik S --glos G [--styl X] --nazwa N [--opis "..."] [--teksty plik.tsv]
           [--tylko 264,187] [--nadpisz] [--watki 4]
                                        cała paczka (już nagrane klipy pomija - można przerwać)
  importuj FOLDER|PLIK.zip --nazwa N [--opis "..."] [--zrodlo "..."]
                                        własne nagrania NNN.wav (dowolna częstotliwość, mono/stereo)
  lista                                 paczki
  sprawdz  N                            kompletność, format, klipy o podejrzanej długości
  odsluch  N                            strona z komunikatami sklejonymi jak w radiu

Silniki (--silnik):
  piper        lokalnie, darmowo. Głosy: polskie modele Pipera (gosia, darkman, mc_speech...).
               --tempo (length_scale, domyślnie 0.95). Wymaga piper-tts.
  gemini       Gemini TTS przez Google Cloud Text-to-Speech, płatne (cały lektor ok. 0,5 $).
               Głosy Gemini (Callirrhoe, Charon, Sulafat...); --styl: nazwa stylu albo własne
               polecenie. Konto serwisowe z integracji Google Cloud w HA albo CLOUD_TTS_KEY.
               Projekt potrzebuje włączonego API platformy AI i roli Vertex AI User.
  gemini-api   ten sam model przez Gemini API; plan darmowy ok. 10 zapytań na dobę - tylko na próbki.
  polly        Amazon Polly. Głosy standardowe Ewa, Maja, Jacek, Jan (dawna IVONA) i neuronowy Ola.
               Standardowe: darmowy próg AWS albo grosze. Wymaga boto3 i poświadczeń AWS
               (aws configure albo AWS_ACCESS_KEY_ID/AWS_SECRET_ACCESS_KEY). --tempo w procentach.
  <własny>     plik ~/leaf/lektory/silniki/<nazwa>.py z funkcją
                   synteza(tekst, glos, opcje) -> (lista próbek int16, częstotliwość)
               i opcjonalnie GLOSY = [...] oraz OPIS = "...".

Style (--styl) dla Gemini: nawigacja-pl (domyślny), nawigacja-en, kontroler, brak - albo dowolny
tekst polecenia, np. --styl "Mów niskim, ciepłym głosem, żwawo, bez przeciągania".

Teksty: OSM2Leaf skins/polish-ui/voice-pl.tsv (kolumna 3), poprawione przez
zasoby/teksty/lektor-poprawki.tsv, a przy --teksty dodatkowo przez własny plik
(klip<TAB>angielski<TAB>polski - np. paczka z innymi tekstami dla żartu).
"""
import argparse
import array
import concurrent.futures as cf
import glob
import hashlib
import html
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import wave

LEAF = os.path.expanduser(os.environ.get('LEAFMOD_HOME', '~/leaf'))
TU = os.path.dirname(os.path.abspath(__file__))
LEKTORY = os.path.join(LEAF, 'lektory')
RATE = 22050
sys.path.insert(0, TU)

GLOSY_GEMINI = ['Callirrhoe', 'Charon', 'Sulafat', 'Algieba', 'Orus', 'Umbriel', 'Kore', 'Aoede', 'Puck', 'Fenrir',
                'Leda', 'Zephyr', 'Achernar', 'Achird', 'Alnilam', 'Autonoe', 'Despina', 'Enceladus', 'Erinome',
                'Gacrux', 'Iapetus', 'Laomedeia', 'Pulcherrima', 'Rasalgethi', 'Sadachbia', 'Sadaltager',
                'Schedar', 'Vindemiatrix', 'Zubenelgenubi', 'Algenib']
GLOSY_POLLY = [('Jacek', 'standard'), ('Jan', 'standard'), ('Ewa', 'standard'), ('Maja', 'standard'), ('Ola', 'neural')]
TEKSTY_PROBKI = ['Za 200 metrów fotoradar.', 'Za 300 metrów skręć w lewo.', 'Jesteś u celu.']


# ---------------------------------------------------------------- dźwięk

def czytaj_wav(p):
    with wave.open(p) as w:
        n, ch, sw, sr = w.getnframes(), w.getnchannels(), w.getsampwidth(), w.getframerate()
        b = w.readframes(n)
    if sw != 2:
        raise ValueError('%s: potrzebne 16 bit' % p)
    a = array.array('h', b)
    if ch > 1:
        a = array.array('h', [sum(a[i:i + ch]) // ch for i in range(0, len(a), ch)])
    return list(a), sr


def przelicz(pcm, z, do=RATE):
    if z == do:
        return pcm
    try:
        import numpy as np
        x = np.asarray(pcm, dtype=np.float64)
        try:
            from math import gcd
            from scipy.signal import resample_poly
            g = gcd(z, do)
            y = resample_poly(x, do // g, z // g)
        except ImportError:
            n = int(len(x) * do / z)
            y = np.interp(np.arange(n) * z / do, np.arange(len(x)), x)
        return [int(v) for v in np.clip(np.round(y), -32768, 32767)]
    except ImportError:
        import glos_porownanie as GP
        return GP.przelicz(pcm, z, do)


def zapisz_wav(p, pcm, sr=RATE):
    tmp = p + '.tmp'
    with wave.open(tmp, 'wb') as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes(array.array('h', pcm).tobytes())
    os.replace(tmp, p)


PASMO_HZ = 5000     # radio oddaje mowę mniej więcej do 5 kHz (nagranie z auta 25.12)


def pasmo(pcm, hz=PASMO_HZ, sr=RATE):
    """Filtr dolnoprzepustowy (FIR, liniowa faza) przed kodowaniem na kartę. Syntezatory (Gemini)
    mają głośne „s/ś/sz” w paśmie 8-11 kHz, którego radio nie odtwarza: ADPCM przy takim sygnale
    gubi się, a w aucie wychodzą z tego stuknięcia i szum na początku słów („skręć”)."""
    import numpy as np
    n = 255
    k = np.arange(n) - (n - 1) / 2
    h = np.sinc(2 * hz / sr * k) * np.kaiser(n, 8.0)
    h /= h.sum()
    y = np.convolve(np.asarray(pcm, dtype=np.float64), h, mode='same')
    return [int(v) for v in np.clip(np.round(y), -32768, 32767)]


def cmd_pasmo(a):
    """Kopia katalogu klipów NNN.wav przepuszczona przez filtr pasma (do budowy karty)."""
    os.makedirs(a.wynik, exist_ok=True)
    n = 0
    for f in sorted(os.listdir(a.katalog)):
        if f[:3].isdigit() and f.endswith('.wav'):
            pcm, sr = czytaj_wav(os.path.join(a.katalog, f))
            zapisz_wav(os.path.join(a.wynik, f), pasmo(przelicz(pcm, sr), a.hz), RATE)
            n += 1
    print('filtr %d Hz: %d klipów -> %s' % (a.hz, n, a.wynik))


def mowa_s(pcm, sr):
    if not pcm:
        return 0.0
    peak = max(abs(x) for x in pcm)
    thr = max(300, peak // 30)
    loud = [i for i, x in enumerate(pcm) if abs(x) > thr]
    return (loud[-1] - loud[0]) / sr if loud else 0.0


def oczekiwane_s(tekst):
    return 0.35 + len(tekst.strip()) / 14.0


def dlugosc_ok(d, tekst):
    e = oczekiwane_s(tekst)
    return 0.35 * e <= d <= 2.2 * e


# ---------------------------------------------------------------- teksty

def osm2leaf(a):
    p = a.osm2leaf or os.path.join(LEAF, 'OSM2Leaf')
    sys.path.insert(0, os.path.join(p, 'tools'))
    return p


def teksty(a):
    o = osm2leaf(a)
    import gid_voice as G
    rows = G.load_tsv(os.path.join(o, 'skins', 'polish-ui', 'voice-pl.tsv'))
    for p in [os.path.join(TU, '..', 'zasoby', 'teksty', 'lektor-poprawki.tsv')] + ([a.teksty] if getattr(a, 'teksty', None) else []):
        if p and os.path.exists(p):
            for k, (e, t) in G.load_tsv(p).items():
                if t:
                    rows[k] = (rows.get(k, (e, ''))[0] or e, t)
    return {k: (e, t) for k, (e, t) in sorted(rows.items()) if t}


# ---------------------------------------------------------------- silniki

class Silnik:
    opis = ''
    rownolegle = 4

    def __init__(self, a):
        self.a = a

    def glosy(self):
        return []

    def synteza(self, tekst):
        raise NotImplementedError

    def opis_ustawien(self):
        return {}


class Piper(Silnik):
    opis = 'Piper, lokalnie i darmowo (polskie modele z rhasspy/piper-voices)'
    rownolegle = 1

    def glosy(self):
        import glos_porownanie as GP
        return ['%s (%s)' % g for g in GP.lista_glosow()]

    def _voice(self):
        if not hasattr(self, '_v'):
            try:
                from piper_tts import PiperVoice, SynthesisConfig
            except ImportError:
                try:
                    from piper import PiperVoice, SynthesisConfig
                except ImportError:
                    sys.exit('brak piper-tts: uruchom pythonem z venv, gdzie jest piper-tts (np. ~/leaf/glos-venv)')
            import glos_porownanie as GP
            glos = self.a.glos.split()[0]
            jak = dict(GP.lista_glosow()).get(glos)
            if not jak:
                sys.exit('Piper nie ma polskiego głosu %s (zobacz: lektor.py silniki)' % glos)
            model = GP.pobierz(glos, jak, os.path.join(LEAF, 'work-pl-ui', 'glosy'))
            self._v = PiperVoice.load(model)
            self._cfg = SynthesisConfig(length_scale=float(self.a.tempo or 0.95))
        return self._v, self._cfg

    def synteza(self, tekst):
        v, cfg = self._voice()
        with tempfile.NamedTemporaryFile(suffix='.wav') as t:
            with wave.open(t.name, 'wb') as w:
                v.synthesize_wav(tekst, w, syn_config=cfg)
            return czytaj_wav(t.name)

    def opis_ustawien(self):
        return {'tempo': float(self.a.tempo or 0.95)}


class GeminiCloud(Silnik):
    opis = 'Gemini TTS przez Google Cloud Text-to-Speech (płatne, styl poleceniem)'

    def glosy(self):
        return GLOSY_GEMINI

    def _styl(self):
        import glos_gemini as GG
        s = self.a.styl or 'nawigacja-pl'
        return dict(GG.STYLE).get(s, s)

    def synteza(self, tekst):
        import glos_gemini as GG
        if not hasattr(self, '_auth'):
            self._auth = GG.klucz_cloud(self.a)
        return GG.mow_cloud(self._auth, self.a.model or 'gemini-3.1-flash-tts-preview', self.a.glos, self._styl(),
                            tekst, rate=RATE)

    def opis_ustawien(self):
        return {'model': self.a.model or 'gemini-3.1-flash-tts-preview', 'styl': self._styl()}


class GeminiApi(GeminiCloud):
    opis = 'Gemini TTS przez Gemini API (plan darmowy ok. 10 zapytań na dobę - na próbki)'
    rownolegle = 1

    def synteza(self, tekst):
        import glos_gemini as GG
        if not hasattr(self, '_key'):
            self._key = GG.klucz(self.a)
        return GG.mow(self._key, self.a.model or 'gemini-3.8-flash-tts', self.a.glos, self._styl(), tekst)

    def opis_ustawien(self):
        return {'model': self.a.model or 'gemini-3.8-flash-tts', 'styl': self._styl()}


class Polly(Silnik):
    opis = 'Amazon Polly (głosy standardowe z IVONY: Jacek, Jan, Ewa, Maja; neuronowy: Ola)'

    def glosy(self):
        return ['%s (%s)' % g for g in GLOSY_POLLY]

    def synteza(self, tekst):
        if not hasattr(self, '_c'):
            try:
                import boto3
            except ImportError:
                sys.exit('brak boto3: uv pip install --python %s boto3' % sys.executable)
            self._c = boto3.client('polly', region_name=os.environ.get('AWS_REGION', 'eu-central-1'))
        glos = self.a.glos.split()[0]
        silnik = dict(GLOSY_POLLY).get(glos, 'standard')
        t, typ = tekst, 'text'
        if self.a.tempo:
            t, typ = '<speak><prosody rate="%s%%">%s</prosody></speak>' % (int(float(self.a.tempo)),
                                                                         html.escape(tekst)), 'ssml'
        r = self._c.synthesize_speech(Text=t, TextType=typ, VoiceId=glos, Engine=silnik, OutputFormat='pcm',
                                      SampleRate='16000', LanguageCode='pl-PL')
        b = r['AudioStream'].read()
        return list(array.array('h', b[:len(b) // 2 * 2])), 16000

    def opis_ustawien(self):
        return {'tempo_procent': self.a.tempo, 'silnik_polly': dict(GLOSY_POLLY).get(self.a.glos.split()[0], 'standard')}


class Wtyczka(Silnik):
    def __init__(self, a, plik):
        super().__init__(a)
        spec = importlib.util.spec_from_file_location('lektor_silnik_' + os.path.basename(plik)[:-3], plik)
        self.m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.m)
        self.opis = getattr(self.m, 'OPIS', 'własny silnik (%s)' % plik)
        self.rownolegle = getattr(self.m, 'ROWNOLEGLE', 1)

    def glosy(self):
        return list(getattr(self.m, 'GLOSY', []))

    def synteza(self, tekst):
        return self.m.synteza(tekst, self.a.glos, {'styl': self.a.styl, 'tempo': self.a.tempo, 'model': self.a.model})


SILNIKI = {'piper': Piper, 'gemini': GeminiCloud, 'gemini-api': GeminiApi, 'polly': Polly}


def wtyczki():
    return {os.path.basename(p)[:-3]: p for p in sorted(glob.glob(os.path.join(LEKTORY, 'silniki', '*.py')))}


def silnik(a):
    if a.silnik in SILNIKI:
        return SILNIKI[a.silnik](a)
    w = wtyczki()
    if a.silnik in w:
        return Wtyczka(a, w[a.silnik])
    sys.exit('nieznany silnik %s (są: %s)' % (a.silnik, ', '.join(list(SILNIKI) + list(w))))


# ---------------------------------------------------------------- paczki

def katalog(nazwa):
    if not nazwa or '/' in nazwa or nazwa.startswith('.'):
        sys.exit('nazwa paczki: litery, cyfry, - i _')
    return os.path.join(LEKTORY, nazwa)


def opis_paczki(nazwa):
    try:
        return json.load(open(os.path.join(katalog(nazwa), 'lektor.json'), encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def paczki():
    """[(nazwa, opis z lektor.json, liczba klipów)] - dla kreatora i polecenia lista."""
    out = []
    for d in sorted(glob.glob(os.path.join(LEKTORY, '*', 'lektor.json'))):
        n = os.path.basename(os.path.dirname(d))
        out.append((n, opis_paczki(n), len(glob.glob(os.path.join(os.path.dirname(d), '[0-9][0-9][0-9].wav')))))
    return out


def zapisz_opis(nazwa, d):
    os.makedirs(katalog(nazwa), exist_ok=True)
    p = os.path.join(katalog(nazwa), 'lektor.json')
    json.dump(d, open(p + '.tmp', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    os.replace(p + '.tmp', p)


def zapisz_teksty(nazwa, tk):
    with open(os.path.join(katalog(nazwa), 'teksty.tsv'), 'w', encoding='utf-8') as f:
        f.write('# klip\tangielski\tpolski (to, co mówi ta paczka)\n')
        for k, (e, t) in sorted(tk.items()):
            if os.path.exists(os.path.join(katalog(nazwa), '%03d.wav' % k)):
                f.write('%d\t%s\t%s\n' % (k, e, t))


# ---------------------------------------------------------------- polecenia

def cmd_silniki(a):
    for n, cls in list(SILNIKI.items()) + [(n, None) for n in wtyczki()]:
        s = cls(a) if cls else Wtyczka(a, wtyczki()[n])
        try:
            g = s.glosy()
        except Exception as e:   # noqa: BLE001
            g = ['(lista niedostępna: %s)' % e]
        print('%-11s %s\n            głosy: %s\n' % (n, s.opis, ', '.join(g) or '-'))
    import glos_gemini as GG
    print('style Gemini (--styl): ' + ', '.join(x for x, _ in GG.STYLE) + ' albo własny tekst polecenia')


def nagraj_klipy(s, zadania, wy, plik, raport):
    """zadania: [(nazwa pliku bez .wav, tekst)]. Zapisuje 22 050 Hz; raport: {nazwa: opis}."""
    lock, zrob, stop = threading.Lock(), [0], threading.Event()
    t0 = time.monotonic()

    def jeden(z):
        if stop.is_set():
            return
        nazwa, tekst = z
        best = None
        for _ in range(3):
            pcm, sr = s.synteza(tekst)
            d = mowa_s(pcm, sr)
            ocena = abs(d - oczekiwane_s(tekst))
            if best is None or ocena < best[0]:
                best = (ocena, pcm, sr, d)
            if dlugosc_ok(d, tekst):
                break
        _, pcm, sr, d = best
        zapisz_wav(os.path.join(wy, nazwa + '.wav'), przelicz(pcm, sr))
        with lock:
            zrob[0] += 1
            if dlugosc_ok(d, tekst):
                raport.pop(nazwa, None)
            else:
                raport[nazwa] = '%s  %.2f s (spodziewane ok. %.2f s)  %s' % (nazwa, d, oczekiwane_s(tekst), tekst)
            if zrob[0] % 10 == 0 or zrob[0] == len(zadania):
                el = time.monotonic() - t0
                print('  %d/%d  (%.0f s, zostało ok. %.0f s)' % (zrob[0], len(zadania), el,
                                                                 el / zrob[0] * (len(zadania) - zrob[0])))
    import glos_gemini as GG
    try:
        with cf.ThreadPoolExecutor(max_workers=max(1, min(a_watki(s), s.rownolegle * 4))) as ex:
            fut = {ex.submit(jeden, z): z for z in zadania}
            for f in cf.as_completed(fut):
                e = f.exception()
                if e:
                    print('  %s: %s' % (fut[f][0], e))
                    if isinstance(e, (GG.Limit, SystemExit)) or 'HTTP 401' in str(e) or 'HTTP 403' in str(e):
                        stop.set()
    except KeyboardInterrupt:
        stop.set()
        print('przerwane - zrobione nagrania zostają')
    if plik:
        with open(plik, 'w', encoding='utf-8') as f:
            f.write('# klipy, których długość odstaje od tekstu - do odsłuchania\n')
            for k in sorted(raport):
                f.write(raport[k] + '\n')


def a_watki(s):
    return getattr(s.a, 'watki', 4) if s.rownolegle > 1 else 1


def cmd_nagraj(a):
    s = silnik(a)
    tk = teksty(a)
    wy = katalog(a.nazwa)
    os.makedirs(wy, exist_ok=True)
    stary = opis_paczki(a.nazwa)
    nowy = {'nazwa': a.nazwa, 'opis': a.opis or stary.get('opis') or '%s, %s' % (a.silnik, a.glos),
            'silnik': a.silnik, 'glos': a.glos, 'ustawienia': s.opis_ustawien(),
            'zrodlo': stary.get('zrodlo') or {'piper': 'Piper (rhasspy/piper-voices), licencja modelu wg jego karty',
                                              'gemini': 'Google Cloud Text-to-Speech (Gemini TTS)',
                                              'gemini-api': 'Gemini API (Gemini TTS)',
                                              'polly': 'Amazon Polly'}.get(a.silnik, a.silnik),
            'teksty': os.path.basename(a.teksty) if a.teksty else 'voice-pl.tsv + lektor-poprawki.tsv',
            'utworzono': stary.get('utworzono') or time.strftime('%Y-%m-%d %H:%M')}
    if stary and (stary.get('silnik'), stary.get('glos')) != (a.silnik, a.glos) and not a.nadpisz:
        sys.exit('paczka %s ma już nagrania %s/%s - inna nazwa albo --nadpisz' % (a.nazwa, stary.get('silnik'), stary.get('glos')))
    zapisz_opis(a.nazwa, nowy)
    chce = {int(x) for x in a.tylko.split(',')} if a.tylko else None
    zad = [('%03d' % k, t) for k, (_, t) in tk.items()
           if (chce is None or k in chce) and (a.nadpisz or chce or not os.path.exists(os.path.join(wy, '%03d.wav' % k)))]
    print('paczka %s: %d klipów do nagrania (%s, głos %s)' % (a.nazwa, len(zad), s.opis, a.glos))
    rp = os.path.join(wy, 'raport.txt')
    raport = {}
    if os.path.exists(rp):
        raport = {l[:3]: l.rstrip('\n') for l in open(rp, encoding='utf-8') if l[:3].isdigit()}
    nagraj_klipy(s, zad, wy, rp, raport)
    zapisz_teksty(a.nazwa, tk)
    n = len(glob.glob(os.path.join(wy, '[0-9][0-9][0-9].wav')))
    print('paczka %s: %d/%d klipów, do odsłuchania %d (raport.txt) -> %s' % (a.nazwa, n, len(tk), len(raport), wy))


def cmd_probka(a):
    s = silnik(a)
    teksty_p = a.tekst or TEKSTY_PROBKI
    wy = a.wynik or os.path.join(os.environ.get('LEAFMOD_WIN', '/mnt/c/Users/wbiel/Downloads/navi leaf'), 'glos', 'probki')
    os.makedirs(wy, exist_ok=True)
    tag = '%s-%s-%s' % (a.silnik, a.glos.split()[0].lower(), hashlib.sha1(json.dumps(s.opis_ustawien(), sort_keys=True).encode()).hexdigest()[:6])
    zad = [('%s-%d' % (tag, i), t) for i, t in enumerate(teksty_p, 1)]
    raport = {}
    nagraj_klipy(s, zad, wy, None, raport)
    rows = []
    idx = os.path.join(wy, 'probki.json')
    try:
        rows = json.load(open(idx, encoding='utf-8'))
    except (OSError, ValueError):
        pass
    rows = [r for r in rows if not r['plik'].startswith(tag)]
    for (n, t) in zad:
        if os.path.exists(os.path.join(wy, n + '.wav')):
            pcm, sr = czytaj_wav(os.path.join(wy, n + '.wav'))
            rows.append({'plik': n + '.wav', 'silnik': a.silnik, 'glos': a.glos, 'ustawienia': s.opis_ustawien(),
                         'tekst': t, 'czas': round(mowa_s(pcm, sr), 2), 'uwaga': n in raport})
    json.dump(rows, open(idx, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    t = ''.join('<tr><td>%s · %s</td><td class="o">%s</td><td>%s</td><td><audio controls preload="none" src="%s"></audio></td><td class="o">%.2f s%s</td></tr>'
                % (html.escape(r['silnik']), html.escape(r['glos']), html.escape(json.dumps(r['ustawienia'], ensure_ascii=False)),
                   html.escape(r['tekst']), r['plik'], r['czas'], ' ⚠ długość' if r['uwaga'] else '') for r in rows)
    open(os.path.join(wy, 'index.html'), 'w', encoding='utf-8').write(
        '<!DOCTYPE html><html lang="pl"><head><meta charset="utf-8"><title>Próbki lektora</title><style>'
        'body{font:14px system-ui,sans-serif;background:#11151a;color:#dde3ea;margin:16px}table{border-collapse:collapse}'
        'td,th{padding:6px 10px;border-bottom:1px solid #26303a;text-align:left;vertical-align:top}.o{color:#8b98a5;max-width:380px}'
        'audio{height:32px;width:240px}</style></head><body><h2>Próbki lektora</h2><p class="o">22 050 Hz jak na karcie '
        '(radio dodatkowo kompresuje do 4-bit ADPCM). Nowe próbki dopisują się do tej strony.</p><table><tr><th>silnik · głos'
        '</th><th>ustawienia</th><th>tekst</th><th>nagranie</th><th>czas</th></tr>%s</table></body></html>' % t)
    print('-> %s' % os.path.join(wy, 'index.html'))


def cmd_importuj(a):
    wy = katalog(a.nazwa)
    if os.path.exists(os.path.join(wy, 'lektor.json')) and not a.nadpisz:
        sys.exit('paczka %s już jest - inna nazwa albo --nadpisz' % a.nazwa)
    tmp = None
    src = a.zrodlo_plikow
    if src.lower().endswith('.zip'):
        import zipfile
        tmp = tempfile.mkdtemp()
        with zipfile.ZipFile(src) as z:
            for i in z.infolist():
                nazwa = os.path.basename(i.filename)
                if nazwa[:3].isdigit() and nazwa.lower().endswith(('.wav', '.mp3', '.ogg', '.flac')):
                    with z.open(i) as f, open(os.path.join(tmp, nazwa), 'wb') as g:
                        shutil.copyfileobj(f, g)
        src = tmp
    os.makedirs(wy, exist_ok=True)
    n, zle = 0, []
    for p in sorted(glob.glob(os.path.join(src, '*'))):
        b = os.path.basename(p)
        if not (b[:3].isdigit() and b.lower().endswith(('.wav', '.mp3', '.ogg', '.flac'))):
            continue
        k = int(b[:3])
        try:
            if b.lower().endswith('.wav'):
                pcm, sr = czytaj_wav(p)
            else:                                    # inne formaty przez ffmpeg
                with tempfile.NamedTemporaryFile(suffix='.wav') as t:
                    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', p, '-ac', '1', '-c:a', 'pcm_s16le', t.name], check=True)
                    pcm, sr = czytaj_wav(t.name)
            zapisz_wav(os.path.join(wy, '%03d.wav' % k), przelicz(pcm, sr))
            n += 1
        except Exception as e:   # noqa: BLE001
            zle.append('%s: %s' % (b, e))
    if tmp:
        shutil.rmtree(tmp, ignore_errors=True)
    zapisz_opis(a.nazwa, {'nazwa': a.nazwa, 'opis': a.opis or 'własne nagrania', 'silnik': 'import',
                          'zrodlo': a.zrodlo or 'własne nagrania', 'utworzono': time.strftime('%Y-%m-%d %H:%M')})
    zapisz_teksty(a.nazwa, teksty(a))
    print('paczka %s: %d nagrań%s' % (a.nazwa, n, ('; nie wczytane: ' + '; '.join(zle)) if zle else ''))
    cmd_sprawdz(a)


def cmd_lista(a):
    p = paczki()
    if not p:
        print('brak paczek w %s (lektor.py nagraj ... albo importuj ...)' % LEKTORY)
    for n, d, k in p:
        print('%-20s %3d klipów  %s  [%s]' % (n, k, d.get('opis', ''), d.get('zrodlo', '')))


def cmd_sprawdz(a):
    wy = katalog(a.nazwa)
    tk = teksty(a)
    jest = {int(os.path.basename(p)[:3]) for p in glob.glob(os.path.join(wy, '[0-9][0-9][0-9].wav'))}
    brak = sorted(set(tk) - jest)
    obce = sorted(jest - set(tk))
    zly_format, dlugosc = [], []
    for k in sorted(jest):
        with wave.open(os.path.join(wy, '%03d.wav' % k)) as w:
            if (w.getnchannels(), w.getsampwidth(), w.getframerate()) != (1, 2, RATE):
                zly_format.append(k)
        if k in tk:
            pcm, sr = czytaj_wav(os.path.join(wy, '%03d.wav' % k))
            if not dlugosc_ok(mowa_s(pcm, sr), tk[k][1]):
                dlugosc.append(k)
    print('paczka %s: %d z %d klipów' % (a.nazwa, len(jest & set(tk)), len(tk)))
    if brak:
        print('  brak %d (kreator uzupełni Piperem): %s%s' % (len(brak), ', '.join(map(str, brak[:20])), '...' if len(brak) > 20 else ''))
    if obce:
        print('  klipy spoza listy tłumaczonych (kreator ich nie użyje): %s' % ', '.join(map(str, obce)))
    if zly_format:
        print('  zły format (potrzebne 22 050 Hz mono 16 bit): %s' % ', '.join(map(str, zly_format)))
    if dlugosc:
        print('  długość odstaje od tekstu (do odsłuchania): %s' % ', '.join(map(str, dlugosc)))
    return not zly_format


def cmd_odsluch(a):
    wy = katalog(a.nazwa)
    cmd = [sys.executable, os.path.join(TU, 'glos_odsluch.py'), '--wav-dir', wy, '--tsv-paczki', os.path.join(wy, 'teksty.tsv')]
    if a.osm2leaf:
        cmd += ['--osm2leaf', a.osm2leaf]
    if a.wynik:
        cmd += ['-o', a.wynik]
    subprocess.run(cmd, check=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--osm2leaf')
    ap.add_argument('--ha-storage', default='/mnt/z/.storage/core.config_entries')
    sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('silniki')
    p.set_defaults(silnik=None, glos='', styl=None, tempo=None, model=None)
    for nazwa in ('probka', 'nagraj'):
        p = sub.add_parser(nazwa)
        p.add_argument('--silnik', required=True)
        p.add_argument('--glos', required=True)
        p.add_argument('--styl')
        p.add_argument('--tempo')
        p.add_argument('--model')
        p.add_argument('--watki', type=int, default=4)
        p.add_argument('--teksty', help='własny TSV z tekstami (klip, angielski, polski)')
        if nazwa == 'probka':
            p.add_argument('--tekst', action='append')
            p.add_argument('-o', '--wynik')
        else:
            p.add_argument('--nazwa', required=True)
            p.add_argument('--opis')
            p.add_argument('--tylko')
            p.add_argument('--nadpisz', action='store_true')
    p = sub.add_parser('importuj')
    p.add_argument('zrodlo_plikow')
    p.add_argument('--nazwa', required=True)
    p.add_argument('--opis')
    p.add_argument('--zrodlo', help='skąd nagrania i na jakiej licencji (trafia do lektor.json)')
    p.add_argument('--nadpisz', action='store_true')
    p.add_argument('--teksty')
    sub.add_parser('lista')
    p = sub.add_parser('pasmo')
    p.add_argument('katalog')
    p.add_argument('-o', '--wynik', required=True)
    p.add_argument('--hz', type=int, default=PASMO_HZ)
    for nazwa in ('sprawdz', 'odsluch'):
        p = sub.add_parser(nazwa)
        p.add_argument('nazwa')
        p.add_argument('--teksty')
        p.add_argument('-o', '--wynik')
    a = ap.parse_args()
    {'silniki': cmd_silniki, 'probka': cmd_probka, 'nagraj': cmd_nagraj, 'importuj': cmd_importuj,
     'lista': cmd_lista, 'pasmo': cmd_pasmo, 'sprawdz': cmd_sprawdz, 'odsluch': cmd_odsluch}[a.cmd](a)


if __name__ == '__main__':
    main()
