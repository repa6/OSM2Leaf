"""Przygotowanie środowiska WSL i sprawdzanie obrazu bazowego (oryginalnej karty)."""
import glob
import hashlib
import os
import shutil
import struct
import subprocess
import sys

from . import konf as K
from . import ui

PAKIETY = ['dialog', 'whiptail', 'mtools', 'osmium-tool', 'wget', 'git', 'unzip', 'curl', 'python3', 'python3-pil',
           'python3-numpy', 'python3-opencv', 'python3-skimage', 'python3-cairocffi']
REPO = {'osm2leaf': 'https://github.com/wbielak-stack/OSM2Leaf', 'osm2clarion': 'https://github.com/neutrinus/osm2clarion'}
# Fork OSM2Leaf (z leafmod w katalogu leafmod/) zastępuje repozytorium autora; stara instalacja
# z remote neutrinus/OSM2Leaf jest przełączana na fork (fork ma całą historię, więc git pull działa).
if K.ZE1:
    # QY8 (ZE1) robi osm2clarion autora: na QY8602NB jest sprawdzony w aucie. Fork neutrinusa rozwija QY7,
    # a OSM2Leaf (łatki programu radia) na kartach ZE1 nie ma zastosowania.
    REPO = {'osm2clarion': 'https://github.com/albertbm/osm2clarion'}
STARE_REPO = {'osm2leaf': ('neutrinus/OSM2Leaf',)}
SKORKA_181 = '94d1d9b45cfe9c68'          # fabryczna skórka X210ECNI.181 (substance.skn)
TFAT_SKN = 0x1C8400400                  # wolumen TFAT16 ze skórką


def naglowek_imageusb(path):
    with open(path, 'rb') as f:
        h = f.read(32)
    try:
        return h.decode('utf-16-le', 'ignore').startswith('imageUSB')
    except Exception:
        return False


def mbr_ok(path):
    with open(path, 'rb') as f:
        d = f.read(512)
    return len(d) == 512 and d[510:512] == b'\x55\xaa'


def partycja_fat(path):
    """offset pierwszej partycji z MBR (wolumen FAT32 karty z \\SystemSD)"""
    with open(path, 'rb') as f:
        d = f.read(512)
    return struct.unpack_from('<I', d, 0x1c6)[0] * 512


def oprogramowanie(path):
    """(numer części, nazwa wersji) z nagłówka NB00 obrazu A"""
    with open(path, 'rb') as f:
        f.seek(0x200000)
        h = f.read(0x80)
    name = h[0x16:0x30].split(b'\0')[0].decode('ascii', 'replace')
    part = h[0x50:0x60].split(b'\0')[0].decode('ascii', 'replace')
    return part, name


def czy_181(path):
    """Stary test (stałe adresy .181); kreator używa zgodnosc.sprawdz."""
    r = subprocess.run([sys.executable, K.narzedzie('leaf_hook.py'), path, '--check', '--site', 'vr,ev,range,vrlong'],
                       capture_output=True, text=True)
    return r.returncode == 0


def skorka_sha(path):
    sys.path.insert(0, os.path.join(K.ustawienia()['osm2leaf'], 'tools'))
    import skin_recolour as R
    cur = R.card_skn(path)[0]
    return hashlib.sha256(cur).hexdigest()[:16]


def karta_ze1(path):
    """CardInfo karty ZE1 (czyta ją cardinfo.py z osm2clarion) albo SystemExit z powodem, czemu się nie nadaje."""
    K.o2c()
    import cardinfo
    try:
        i = cardinfo.read(path)
    except cardinfo.CardError as e:
        raise SystemExit('to nie jest obraz karty Clarion: %s' % e)
    jest = '%s, %s, rynek: %s' % (i.series, i.app or 'wersja nieznana', i.market or 'nieznany')
    if i.series != 'QY8' or i.generation != 218:
        raise SystemExit('to nie jest karta Leafa ZE1 (potrzebna QY8 generacji G218, a jest: %s).\n'
                         'Do karty Leafa 2011-2017 służy zwykłe "leafmod".' % jest)
    if i.japanese or i.market != 'Europe':
        raise SystemExit('leafmod dla ZE1 obsługuje tylko karty europejskie (jest: %s)' % jest)
    if not i.tiles or not i.data_version:
        raise SystemExit('na karcie nie ma kafelków mapy albo ich wersji - kopia jest niepełna?')
    return i


def opis_karty_ze1(path):
    i = karta_ze1(path)
    return '\n'.join(['plik: %s' % path,
                      'wielkość: %.2f GiB%s' % (i.gib, '' if i.stock_size else ' (INNA niż fabryczna karta QY8, 14-16 GiB)'),
                      'oprogramowanie: %s (Leaf ZE1)' % i.app,
                      'baza map: %s, DATA VERSION %s, kafelków: %d' % (i.db_code or '?', i.data_version, i.tiles),
                      'wolne miejsce: %s' % ('%.2f GiB' % (i.free_bytes / (1 << 30)) if i.free_bytes is not None else '?')])


def kopia_dla_windows(img):
    kw = K.ustawienia().get('kopia_windows')
    if not kw:
        return
    if os.path.isdir(kw) and K.wolne_gb(kw) > os.path.getsize(img) / 1e9 + 0.5:
        ui.naglowek('kopia dla Windows: %s' % kw)
        K.kopia_rzadka(img, os.path.join(kw, os.path.basename(img)), 'kopia dla Windows')
    else:
        ui.uwaga('nie kopiuję do %s (brak katalogu albo za mało miejsca)' % kw)


def opis_karty(path):
    if K.ZE1:
        return opis_karty_ze1(path)
    part, name = oprogramowanie(path)
    out = ['plik: %s' % path, 'wielkość: %d B%s' % (os.path.getsize(path), '' if os.path.getsize(path) == K.OBRAZ_B else ' (INNA niż SDC08-EVEUR 8057257984)'),
           'oprogramowanie: %s, część %s' % (name, part)]
    try:
        s = skorka_sha(path)
        out.append('skórka: %s%s' % (s, ' (fabryczna .181)' if s == SKORKA_181 else ''))
    except Exception as e:
        out.append('skórka: nie odczytana (%s)' % e)
    wb = pliki_wb(path)
    if wb:
        out.append('programy pod przyciskami na karcie: %s' % ', '.join(wb))
    try:
        r = subprocess.run([sys.executable, K.narzedzie('adresy.py'), path, '--osm2leaf', K.ustawienia()['osm2leaf']],
                           capture_output=True, text=True)
        out.append('zgodność z łatkami (✓ pewne, ? możliwe, ✗ niemożliwe):')
        out += ['  ' + l for l in (r.stdout.strip().splitlines()[1:] if r.returncode == 0 else [r.stderr.strip()[-200:]])]
    except Exception as e:
        out.append('zgodność z łatkami: nie sprawdzona (%s)' % e)
    try:
        r = subprocess.run([sys.executable, K.narzedzie('card_selflock.py'), 'status', path], capture_output=True, text=True)
        mcl = r.returncode == 0 and r.stdout.count('= MapCardLock') == 2
        out.append('samoblokada (obraz B): %s' % ('TAK (wblock.exe w obu bankach)' if mcl else 'nie'))
    except Exception as e:
        out.append('samoblokada: nie sprawdzona (%s)' % e)
    return '\n'.join(out)


def pliki_wb(path):
    """nazwy WB*.* w katalogu głównym wolumenu FAT32 karty"""
    try:
        with open(path, 'rb') as f:
            def rd(o, n):
                f.seek(o)
                return f.read(n)
            base = partycja_fat(path)
            bs = rd(base, 512)
            bps, spc, res, nf = struct.unpack_from('<HBHB', bs, 11)
            spf, root = struct.unpack_from('<I', bs, 36)[0], struct.unpack_from('<I', bs, 44)[0]
            dat = base + res * bps + nf * spf * bps
            raw = rd(dat + (root - 2) * bps * spc, bps * spc)
        out = []
        for i in range(0, len(raw), 32):
            e = raw[i:i + 32]
            if e[0] == 0:
                break
            if e[0] == 0xe5 or e[11] == 0x0f or not e[:2] == b'WB':
                continue
            out.append(e[:8].decode('ascii', 'replace').strip() + '.' + e[8:11].decode('ascii', 'replace').strip())
        return out
    except Exception:
        return []


def baza_ok():
    """Ścieżka czystego obrazu oryginalnej karty; pyta i przygotowuje, jeśli go nie ma."""
    u = K.ustawienia()
    b = u.get('baza')
    if b and os.path.exists(b) and mbr_ok(b):
        return b
    kat = '/mnt/d/Leaf/MapBackup' + ('-ZE1' if K.ZE1 else '')
    kand = [p for p in glob.glob(kat + '/oryginal*') + glob.glob(os.path.join(K.LEAF, 'out', 'oryginal*'))
            if os.path.isfile(p)]
    src = ui.tekst('Ścieżka kopii ORYGINALNEJ karty mapy (obraz z ImageUSB/Win32DiskImager, ścieżka w WSL):',
                   kand[0] if kand else kat + '/oryginal.bin')
    if not os.path.isfile(src):
        raise SystemExit('nie ma pliku %s' % src)
    if K.ZE1 and not naglowek_imageusb(src):
        karta_ze1(src)                      # przed kopiowaniem 16 GB
    dst = os.path.join(K.LEAF, 'baza.img')
    if naglowek_imageusb(src):
        ui.naglowek('obraz z ImageUSB: zdejmuję 512-bajtowy nagłówek -> %s' % dst)
        K.run(['dd', 'if=' + src, 'of=' + dst, 'bs=4M', 'iflag=skip_bytes', 'skip=512', 'conv=sparse',
               'status=progress'], zywo=True, opis='zdejmowanie nagłówka ImageUSB')
    elif os.path.abspath(src) != dst:
        if ui.tak_nie('Skopiować obraz do %s (leafmod nigdy nie zmienia pliku bazowego, kopia chroni oryginał)?' % dst):
            K.kopia_rzadka(src, dst)
        else:
            dst = src
    if not mbr_ok(dst):
        raise SystemExit('%s nie wygląda na obraz karty (brak MBR)' % dst)
    if K.ZE1:
        karta_ze1(dst)
    u['baza'] = dst
    K.zapisz()
    ui.info('Obraz bazowy:\n\n' + opis_karty(dst))
    return dst


def setup():
    K.katalogi()
    u = K.ustawienia()
    ui.naglowek('pakiety systemowe')
    brak = [p for p in PAKIETY if subprocess.run(['dpkg', '-s', p], capture_output=True).returncode]
    if brak:
        K.run(['sudo', 'apt-get', 'update'], check=False, opis='apt update')
        K.run(['sudo', 'apt-get', 'install', '-y'] + brak, opis='instalacja: ' + ' '.join(brak))
    else:
        print('wszystkie są: ' + ' '.join(PAKIETY))
    ui.naglowek('uv (Python dla osm2clarion i lektora)')
    if not shutil.which('uv') and not os.path.exists(os.path.expanduser('~/.local/bin/uv')):
        K.run(['sh', '-c', 'curl -LsSf https://astral.sh/uv/install.sh | sh'], opis='instalacja uv')
    if os.path.expanduser('~/.local/bin') not in os.environ.get('PATH', ''):
        os.environ['PATH'] = os.path.expanduser('~/.local/bin') + ':' + os.environ.get('PATH', '')
    print(subprocess.run(['uv', '--version'], capture_output=True, text=True).stdout.strip())
    for key, url in REPO.items():
        ui.naglowek('repozytorium %s' % url)
        d = u[key]
        if os.path.isdir(os.path.join(d, '.git')):
            r = subprocess.run(['git', '-C', d, 'remote', 'get-url', 'origin'], capture_output=True, text=True)
            if any(x.lower() in r.stdout.lower() for x in STARE_REPO.get(key, ())):
                K.run(['git', '-C', d, 'remote', 'set-url', 'origin', url], opis='przełączenie %s na %s' % (os.path.basename(d), url))
            kod, _ = K.run(['git', '-C', d, 'pull', '--ff-only'], check=False, opis='git pull %s' % os.path.basename(d))
            if kod:
                ui.uwaga('NIE zaktualizowano %s (lokalne zmiany?). Sprawdź: git -C %s status' % (d, d))
                ui.info('Repozytorium %s NIE zostało zaktualizowane (np. lokalne zmiany w plikach).\n'
                        'Sprawdź: git -C %s status\nBudowa użyje starej wersji.' % (d, d))
        else:
            K.run(['git', 'clone', url, d], opis='git clone %s' % os.path.basename(d))
    ui.naglowek('obraz bazowy (oryginalna karta)')
    baza_ok()
    ui.naglowek('kopie gotowych obrazów po stronie Windows')
    w = ui.tekst('Katalog (w WSL) na kopie gotowych obrazów, widoczny z Windows (pusty = nie kopiuj):',
                 u.get('kopia_windows', ''))
    u['kopia_windows'] = w
    K.zapisz()
    ui.naglowek('kontrola osm2clarion (doctor)')
    # profil poland jest dla kart QY7; kartę ZE1 doctor sprawdza bez profilu
    K.run(['uv', 'run', 'build.py', 'doctor'] + ([] if K.ZE1 else ['--profile', 'poland']) + ['--base', u['baza']], cwd=u['osm2clarion'],
          check=False, zywo=True, opis='kontrola osm2clarion')
    ui.info('Środowisko gotowe. Uwagi z "doctor" (WARN/FAIL) są powyżej w terminalu.')
