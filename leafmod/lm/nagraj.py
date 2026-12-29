"""Nagrywanie obrazu na kartę SD z WSL.

Dwie drogi, wybierane automatycznie:
  1. czytnik widoczny w WSL jako /dev/sdX (np. czytnik USB podpięty przez usbipd-win) -> dd
  2. inaczej przez Windows: PowerShell z uprawnieniami administratora pisze na \\\\.\\PhysicalDriveN
     (działa z czytnikiem USB i wbudowanym). Okno UAC trzeba zatwierdzić.
Zabezpieczenia: tylko dyski wymienne / USB / SD, nie systemowe i nie rozruchowe, od 7,5 do 64 GB,
z potwierdzeniem numeru dysku.
"""
import json
import os
import shutil
import subprocess
import time

from . import konf as K
from . import ui

MIN_B = 7_500_000_000
MAX_B = 64_500_000_000
PS = '/mnt/c/Windows/System32/WindowsPowerShell/v1.0/powershell.exe'


def gb(b):
    return '%.1f GB' % (b / 1e9)


# ---------------------------------------------------------------- WSL

def dyski_wsl():
    if not shutil.which('lsblk'):
        return []
    r = subprocess.run(['lsblk', '-J', '-b', '-d', '-o', 'NAME,SIZE,TRAN,RM,MODEL,TYPE,MOUNTPOINT'],
                       capture_output=True, text=True)
    try:
        devs = json.loads(r.stdout)['blockdevices']
    except Exception:
        return []
    out = []
    for d in devs:
        size = int(d.get('size') or 0)
        if d.get('type') != 'disk' or not (MIN_B <= size <= MAX_B):
            continue
        if not (d.get('tran') == 'usb' or str(d.get('rm')) in ('1', 'True', 'true')):
            continue
        out.append({'dev': '/dev/' + d['name'], 'size': size, 'model': (d.get('model') or '').strip()})
    return out


def nagraj_wsl(img, d):
    ui.naglowek('nagrywanie %s -> %s (%s %s)' % (img, d['dev'], d['model'], gb(d['size'])))
    K.run(['sudo', 'umount', d['dev'] + '?*'], check=False, opis='odmontowanie')
    K.run(['sudo', 'dd', 'if=' + img, 'of=' + d['dev'], 'bs=4M', 'status=progress', 'conv=fsync', 'oflag=direct'], zywo=True, opis='zapis na kartę')
    if ui.tak_nie('Zapisane. Sprawdzić zapis (odczyt i porównanie całej karty, kilka minut)?'):
        n = os.path.getsize(img)
        kod, _ = K.run(['sudo', 'cmp', '-n', str(n), img, d['dev']], check=False, opis='porównanie karty z obrazem')
        ui.info('Karta zgodna z obrazem.' if kod == 0 else 'RÓŻNICE między kartą a obrazem! Nagraj jeszcze raz.')


# ---------------------------------------------------------------- Windows

def ps(cmd):
    r = subprocess.run([PS, '-NoProfile', '-NonInteractive', '-Command', cmd], capture_output=True, text=True,
                       errors='replace')
    return r.stdout


def dyski_windows():
    if not os.path.exists(PS):
        return []
    out = ps('Get-Disk | Select-Object Number,FriendlyName,BusType,Size,IsBoot,IsSystem | ConvertTo-Json -Compress')
    try:
        js = json.loads(out)
    except Exception:
        return []
    if isinstance(js, dict):
        js = [js]
    res = []
    for d in js:
        bus = str(d.get('BusType'))
        # BusType bywa liczbą (7 = USB, 12 = SD, 13 = MMC) albo nazwą
        usb = bus in ('USB', 'SD', 'MMC', '7', '12', '13')
        size = int(d.get('Size') or 0)
        if usb and not d.get('IsBoot') and not d.get('IsSystem') and MIN_B <= size <= MAX_B:
            res.append({'nr': int(d['Number']), 'size': size, 'model': d.get('FriendlyName', ''), 'bus': bus})
    return res


def winpath_u(p):
    return subprocess.run(['wslpath', '-u', p], capture_output=True, text=True).stdout.strip()


def winpath(p):
    r = subprocess.run(['wslpath', '-w', p], capture_output=True, text=True)
    return r.stdout.strip()


def nagraj_windows(img, d, weryfikuj):
    src = img
    kw = K.ustawienia().get('kopia_windows')
    kopia = os.path.join(kw, os.path.basename(img)) if kw else None
    if kopia and os.path.exists(kopia) and os.path.getsize(kopia) == os.path.getsize(img):
        src = kopia          # proces administratora czyta dysk Windows pewniej niż \\wsl.localhost
    # skrypty i log w %TEMP% Windows: proces administratora nie zawsze widzi \\wsl.localhost
    tmpw = subprocess.run(['cmd.exe', '/c', 'echo %TEMP%'], capture_output=True, text=True, cwd='/mnt/c').stdout.strip()
    tmp = os.path.join(winpath_u(tmpw), 'leafmod')
    os.makedirs(tmp, exist_ok=True)
    for f in ('nagraj.ps1', 'nagraj_start.ps1'):
        shutil.copy(os.path.join(K.NARZ, 'lm', f), os.path.join(tmp, f))     # pliki mają BOM UTF-8 (PowerShell 5.1)
    log = os.path.join(tmp, 'nagrywanie.log')
    if os.path.exists(log):
        os.remove(log)
    if src == img and img.startswith('/home'):
        ui.uwaga('obraz czytany z dysku WSL przez \\\\wsl.localhost - jeśli Windows go nie znajdzie, ustaw "kopia_windows"')
    ui.naglowek('nagrywanie przez Windows: dysk %d (%s, %s) <- %s' % (d['nr'], d['model'], gb(d['size']), winpath(src)))
    print('Zatwierdź okno "Kontrola konta użytkownika" (UAC). Postęp jest w nowym oknie PowerShell;'
          ' po zakończeniu naciśnij w nim Enter.')
    cmd = [PS, '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', winpath(os.path.join(tmp, 'nagraj_start.ps1')),
           '-Disk', str(d['nr']), '-Image', winpath(src), '-Log', winpath(log)] + (['-Verify'] if weryfikuj else [])
    subprocess.run(cmd, cwd='/mnt/c')
    time.sleep(1)
    txt = open(log, encoding='utf-8', errors='replace').read() if os.path.exists(log) else ''
    print(txt[-3000:])
    if 'GOTOWE' in txt:
        ui.info('Karta nagrana%s.\nWysuń ją bezpiecznie%s.'
                % (' i sprawdzona' if 'ZGODNA' in txt else '',
                   '' if K.ZE1 else ' i zablokuj w aucie (tryb aktualizacji + LeafSDTools)'))
    else:
        ui.info('Nagrywanie się nie powiodło albo zostało przerwane.\nLog: %s' % log)


# ---------------------------------------------------------------- wybór

def nagraj(img=None):
    if not img:
        kat = K.MAPY if K.ZE1 else K.KARTY       # na ZE1 obraz z mapą jest gotową kartą
        obrazy = sorted([os.path.join(kat, f) for f in os.listdir(kat) if f.endswith('.img')]
                        if os.path.isdir(kat) else [], key=os.path.getmtime, reverse=True)
        if not obrazy:
            ui.info('Brak obrazów w %s. Najpierw zbuduj %s.' % (kat, 'mapę' if K.ZE1 else 'kartę'))
            return
        img = ui.menu('Który obraz nagrać?', [(p, '%s  (%s)' % (os.path.basename(p), time.strftime(
            '%Y-%m-%d %H:%M', time.localtime(os.path.getmtime(p))))) for p in obrazy])
    n = os.path.getsize(img)
    wsl = dyski_wsl()
    win = [] if wsl else dyski_windows()
    poz = [('wsl:' + d['dev'], 'WSL %s  %s  %s' % (d['dev'], gb(d['size']), d['model'])) for d in wsl]
    poz += [('win:%d' % d['nr'], 'Windows dysk %d  %s  %s (%s)' % (d['nr'], gb(d['size']), d['model'], d['bus']))
            for d in win]
    if not poz:
        ui.info('Nie widzę karty SD 7,5-64 GB.\n\n'
                '- Włóż kartę do czytnika i spróbuj ponownie.\n'
                '- Karta musi być ODBLOKOWANA (zablokowanej Windows nie widzi jako dysku z danymi).\n'
                '- Czytnik USB można też podpiąć do WSL: usbipd (winget install usbipd), '
                'potem "usbipd attach --wsl --busid X-Y".\n'
                '- Zawsze można nagrać ręcznie: Win32DiskImager / ImageUSB, plik %s' % img)
        return
    w = ui.menu('Na którą kartę nagrać %s (%s)?\nWSZYSTKO NA KARCIE ZOSTANIE ZASTĄPIONE.' % (os.path.basename(img), gb(n)),
                poz)
    if w.startswith('wsl:'):
        d = next(x for x in wsl if x['dev'] == w[4:])
        if d['size'] < n:
            ui.info('Karta jest za mała (%s < %s).' % (gb(d['size']), gb(n)))
            return
        kto = ui.tekst('Na pewno %s? Wpisz nazwę urządzenia, żeby potwierdzić:' % d['dev'], '')
        if kto != d['dev']:
            return
        nagraj_wsl(img, d)
    else:
        d = next(x for x in win if x['nr'] == int(w[4:]))
        if d['size'] < n:
            ui.info('Karta jest za mała (%s < %s).' % (gb(d['size']), gb(n)))
            return
        kto = ui.tekst('Na pewno dysk %d (%s, %s)? Wpisz numer dysku, żeby potwierdzić:' % (d['nr'], d['model'], gb(d['size'])), '')
        if kto.strip() != str(d['nr']):
            return
        nagraj_windows(img, d, ui.tak_nie('Po nagraniu sprawdzić zapis (odczyt całej karty, kilka minut)?'))
