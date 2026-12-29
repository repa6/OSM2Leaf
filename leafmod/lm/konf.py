"""Ścieżki, ustawienia i uruchamianie poleceń z logiem."""
import datetime
import hashlib
import json
import os
import shlex
import shutil
import subprocess
import sys
import time

NARZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))     # katalog leafmod (z paczki)
AUTO = os.environ.get('LEAFMOD_AUTO', 'ZE0').upper()                    # ZE0 (Clarion QY7) albo ZE1 (Clarion QY8, G218)
if AUTO not in ('ZE0', 'ZE1'):
    raise SystemExit('LEAFMOD_AUTO=%s: znam tylko ZE0 i ZE1' % AUTO)
ZE1 = AUTO == 'ZE1'
# katalog roboczy użytkownika; ZE1 ma osobny, żeby obrazy, zestawy i repozytoria dwóch aut się nie mieszały
LEAF = os.path.expanduser(os.environ.get('LEAFMOD_HOME') or ('~/leaf-ze1' if ZE1 else '~/leaf'))
DANE = os.path.join(LEAF, 'leafmod-dane')                               # zestawy, plany, ustawienia
PLIK = os.path.join(DANE, 'ustawienia.json')
ZESTAWY = os.path.join(DANE, 'zestawy')
PLANY = os.path.join(DANE, 'plany')
OSM = os.path.join(DANE, 'osm')
MAPY = os.path.join(LEAF, 'mapy')        # obrazy kart z mapą (wynik osm2clarion)
KARTY = os.path.join(LEAF, 'karty')      # gotowe obrazy kart
PRACA = os.path.join(LEAF, 'work')       # katalogi robocze osm2clarion

DOMYSLNE = {
    'baza': '',                                   # czysty obraz oryginalnej karty (bez nagłówka ImageUSB)
    'osm2clarion': os.path.join(LEAF, 'osm2clarion'),
    'osm2leaf': os.path.join(LEAF, 'OSM2Leaf'),
    'kopia_windows': '/mnt/d/Leaf/MapBackup' + ('-ZE1' if ZE1 else ''),    # gdzie kopiować gotowe obrazy (pusty = nie kopiuj)
    'osm_url': 'https://download.geofabrik.de/europe/poland-latest.osm.pbf',
    'osm_max_dni': 14,
}
OBRAZ_B = 8057257984                     # wielkość karty SDC08-EVEUR

_ust = None


def ustawienia():
    global _ust
    if _ust is None:
        _ust = dict(DOMYSLNE)
        if os.path.exists(PLIK):
            with open(PLIK, encoding='utf-8') as f:
                _ust.update(json.load(f))
    return _ust


def zapisz():
    os.makedirs(DANE, exist_ok=True)
    with open(PLIK, 'w', encoding='utf-8') as f:
        json.dump(ustawienia(), f, ensure_ascii=False, indent=1)


def katalogi():
    for d in (DANE, ZESTAWY, PLANY, OSM, MAPY, KARTY, PRACA):
        os.makedirs(d, exist_ok=True)


def teraz():
    return datetime.datetime.now().strftime('%Y-%m-%d %H:%M')


GADATLIWY = os.environ.get('LEAFMOD_GADATLIWY', '') not in ('', '0')
_KR = '⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏'


def _czas(t):
    t = int(t)
    return '%d:%02d:%02d' % (t // 3600, t // 60 % 60, t % 60) if t >= 3600 else '%d:%02d' % (t // 60, t % 60)


def pasek(frac, w=24):
    frac = max(0.0, min(1.0, frac))
    n = int(frac * w)
    return '[' + '█' * n + '░' * (w - n) + '] %3d%%' % int(frac * 100)


def _linia(t):
    cols = shutil.get_terminal_size((100, 30)).columns
    sys.stdout.write('\r\033[K' + t[:cols - 1])
    sys.stdout.flush()


def run(cmd, log=None, cwd=None, check=True, env=None, opis=None, zywo=False, postep=None):
    """Uruchom polecenie. Domyślnie cicho: jedna linia stanu (wskaźnik, czas, opcjonalny pasek), wyjście
    tylko do logu; przy błędzie ostatnie linie. zywo=True: wyjście programu na ekran (wget, dd, doctor).
    postep(linia) -> (ułamek 0..1 albo None, tekst) aktualizuje linię stanu. Zwraca (kod, ostatnie linie)."""
    import threading
    cmd = [str(c) for c in cmd]
    if cmd and cmd[0] == 'sudo' and subprocess.run(['sudo', '-n', 'true'], capture_output=True).returncode:
        # sudo zapyta o hasło: pytanie musi być widoczne, więc najpierw osobno, bez linii stanu
        print('  (sudo prosi o hasło do Ubuntu)', flush=True)
        if subprocess.run(['sudo', '-v']).returncode:
            raise SystemExit('sudo: nie podano hasła')
    if log is None:
        os.makedirs(DANE, exist_ok=True)
        log = os.path.join(DANE, 'ostatnie.log')
    opis = opis or os.path.basename(cmd[1] if cmd[0].endswith('python3') and len(cmd) > 1 else cmd[0])
    lf = open(log, 'a', encoding='utf-8')
    lf.write('\n+ %s\n' % ' '.join(shlex.quote(c) for c in cmd))
    lf.flush()
    t0 = time.time()
    if zywo or GADATLIWY:
        if GADATLIWY:
            print('\033[2m+ %s\033[0m' % ' '.join(shlex.quote(c) for c in cmd), flush=True)
        else:
            print('  %s' % opis, flush=True)
    tail = []
    stan = {'frac': None, 'txt': ''}
    p = subprocess.Popen(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                         errors='replace', env=env, bufsize=1)

    def czytaj():
        for line in p.stdout:
            lf.write(line)
            tail.append(line.rstrip('\n'))
            if len(tail) > 400:
                del tail[:200]
            if zywo or GADATLIWY:
                sys.stdout.write(line)
                sys.stdout.flush()
            if postep:
                try:
                    r = postep(line)
                    if r:
                        stan['frac'], stan['txt'] = r
                except Exception:
                    pass
    th = threading.Thread(target=czytaj, daemon=True)
    th.start()
    i = 0
    while th.is_alive():
        th.join(0.25)
        if not (zywo or GADATLIWY):
            i += 1
            extra = (' ' + pasek(stan['frac']) if stan['frac'] is not None else '') + (' ' + stan['txt'] if stan['txt'] else '')
            _linia('  %s %s  %s%s' % (_KR[i % len(_KR)], opis, _czas(time.time() - t0), extra))
    p.wait()
    lf.write('[kod wyjścia %d]\n' % p.returncode)
    lf.close()
    dt = _czas(time.time() - t0)
    if not (zywo or GADATLIWY):
        _linia('  %s %s  %s' % ('✓' if p.returncode == 0 else '✗', opis, dt))
        sys.stdout.write('\n')
        if p.returncode and check:
            print('\n'.join('    ' + l for l in tail[-25:]))
            print('  pełny log: %s' % log)
    if check and p.returncode:
        raise SystemExit('nie udało się: %s (log: %s)' % (opis, log))
    return p.returncode, tail


def o2c():
    """tools/ z osm2clarion na ścieżce importu"""
    t = os.path.join(ustawienia()['osm2clarion'], 'tools')
    if not os.path.isdir(t):
        raise SystemExit('brak osm2clarion w %s - uruchom: leafmod%s setup' % (os.path.dirname(t), '-ze1' if ZE1 else ''))
    if t not in sys.path:
        sys.path.insert(0, t)


def py(*args, **kw):
    return run([sys.executable] + list(args), **kw)


def narzedzie(nazwa):
    return os.path.join(NARZ, 'narzedzia', nazwa)


def zasob(*czesci):
    return os.path.join(NARZ, 'zasoby', *czesci)


def sha16(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for b in iter(lambda: f.read(1 << 22), b''):
            h.update(b)
    return h.hexdigest()[:16]


def kopia_rzadka(src, dst, opis=None):
    """Kopia obrazu 8 GB z zachowaniem dziur (puste bloki 4 MB są pomijane) i postępem co 0,1%
    w jednej linii: procent, MB/s i szacowany czas do końca."""
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    if os.path.exists(dst):
        os.remove(dst)
    opis = opis or 'kopiowanie %s' % os.path.basename(src)
    total = os.path.getsize(src) or 1
    BS = 4 << 20
    zero = bytes(BS)
    t0 = t_ekran = time.time()
    done, i = 0, 0
    try:
        with open(src, 'rb', buffering=0) as fi, open(dst, 'wb') as fo:
            while True:
                buf = fi.read(BS)
                if not buf:
                    break
                if buf == zero[:len(buf)]:
                    fo.seek(len(buf), 1)          # dziura w pliku docelowym
                else:
                    fo.write(buf)
                done += len(buf)
                now = time.time()
                if now - t_ekran >= 0.25:
                    t_ekran, i = now, i + 1
                    dt = now - t0
                    mbs = done / dt / 1e6 if dt > 0 else 0
                    eta = (total - done) / (done / dt) if done and dt > 0 else 0
                    _linia('  %s %s  %s %s  %.1f%%  %.0f MB/s  zostało %s' % (
                        _KR[i % len(_KR)], opis, _czas(dt), pasek(done / total), done * 100.0 / total, mbs, _czas(eta)))
            fo.truncate(total)
            fo.flush()
            os.fsync(fo.fileno())
    except OSError as e:
        _linia('  ✗ %s  %s' % (opis, _czas(time.time() - t0)))
        sys.stdout.write('\n')
        raise SystemExit('kopiowanie nie powiodło się: %s -> %s (%s)' % (src, dst, e))
    _linia('  ✓ %s  %s' % (opis, _czas(time.time() - t0)))
    sys.stdout.write('\n')


def wolne_gb(path):
    d = path
    while d and not os.path.exists(d):
        d = os.path.dirname(d)
    return shutil.disk_usage(d or '/').free / 1e9


def slug(nazwa):
    import re
    import unicodedata
    s = unicodedata.normalize('NFKD', nazwa.replace('ł', 'l').replace('Ł', 'L')).encode('ascii', 'ignore').decode()
    s = re.sub(r'[^a-z0-9]+', '-', s.lower()).strip('-')
    return s or 'zestaw'


def wczytaj_json(path, domyslnie=None):
    if not os.path.exists(path):
        return domyslnie
    with open(path, encoding='utf-8') as f:
        return json.load(f)


def zapisz_json(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)
