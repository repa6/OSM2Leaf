"""Okna dialogowe: whiptail, a bez niego (albo z LEAFMOD_UI=tekst) zwykłe pytania w terminalu."""
import os
import shutil
import subprocess
import sys

TITLE = 'leafmod'
_TRYB = os.environ.get('LEAFMOD_UI', '')
# dialog obsługuje mysz (klikanie w Windows Terminal), whiptail tylko klawiaturę
_WT = None if _TRYB == 'tekst' else (shutil.which('whiptail') if _TRYB == 'whiptail' else
                                    (shutil.which('dialog') or shutil.which('whiptail')))
_DIALOG = bool(_WT) and os.path.basename(_WT) == 'dialog'


class Anulowano(Exception):
    """Użytkownik wybrał Anuluj / Esc."""


def _size():
    c, r = shutil.get_terminal_size((100, 30))
    return max(min(r - 2, 34), 12), max(min(c - 4, 110), 60)


def _przytnij(t, n):
    return t if len(t) <= n else t[:n - 1] + '…'


def _wt(args, ok='OK (Enter)', cancel='Wstecz (Esc)'):
    h, w = _size()
    if _DIALOG:
        btn = ['--ok-label', ok, '--cancel-label', cancel, '--yes-label', 'Tak', '--no-label', 'Nie']
        args = [a if a != '--notags' else '--no-tags' for a in args]
    else:
        btn = ['--ok-button', ok, '--cancel-button', cancel, '--yes-button', 'Tak', '--no-button', 'Nie']
    cmd = [_WT, '--title', TITLE, '--backtitle', 'leafmod: karta nawigacji Nissan Leaf %s   ' % os.environ.get('LEAFMOD_AUTO', 'ZE0').upper() +
           '(strzałki/mysz, Enter = wybierz, Esc = wstecz)'] + btn + args
    cmd = [str(x) for x in cmd]
    cmd = [x.replace('{H}', str(h)).replace('{W}', str(w)).replace('{L}', str(max(h - 8, 4))) for x in cmd]
    r = subprocess.run(cmd, stderr=subprocess.PIPE, text=True)
    if r.returncode != 0:
        raise Anulowano()
    return r.stderr.strip()


def _ask(prompt):
    try:
        return input(prompt)
    except EOFError:
        raise Anulowano()


def info(tekst):
    if _WT:
        _wt(['--msgbox', tekst, '{H}', '{W}'])
    else:
        print('\n' + tekst + '\n')
        _ask('[Enter] ')


def tak_nie(tekst, domyslnie_tak=True):
    if _WT:
        try:
            _wt(['--yesno', tekst, '{H}', '{W}'] + ([] if domyslnie_tak else ['--defaultno']))
            return True
        except Anulowano:
            return False
    while True:
        a = _ask('%s [%s] ' % (tekst, 'T/n' if domyslnie_tak else 't/N')).strip().lower()
        if not a:
            return domyslnie_tak
        if a in ('t', 'tak', 'y', 'yes'):
            return True
        if a in ('n', 'nie', 'no'):
            return False


def tekst(pytanie, domyslny=''):
    if _WT:
        return _wt(['--inputbox', pytanie, '{H}', '{W}', domyslny])
    a = _ask('%s [%s]: ' % (pytanie, domyslny)).strip()
    return a or domyslny


def menu(pytanie, pozycje, domyslna=None):
    """pozycje: [(znacznik, opis)] -> znacznik"""
    if _WT:
        w = _size()[1]
        args = ['--notags', '--menu', pytanie, '{H}', '{W}', '{L}']
        if domyslna:
            args = ['--default-item', domyslna] + args
        for t, o in pozycje:
            args += [t, _przytnij(o, w - 12)]
        return _wt(args)
    print('\n' + pytanie)
    for i, (t, o) in enumerate(pozycje, 1):
        print('  %2d) %s' % (i, o))
    while True:
        a = _ask('wybór [%s]: ' % (next((i for i, (t, _) in enumerate(pozycje, 1) if t == domyslna), 1))).strip()
        if not a and domyslna:
            return domyslna
        if not a:
            return pozycje[0][0]
        if a.isdigit() and 1 <= int(a) <= len(pozycje):
            return pozycje[int(a) - 1][0]
        if a in ('q', 'x', '0'):
            raise Anulowano()


def wybor_wielu(pytanie, pozycje):
    """pozycje: [(znacznik, opis, czy_wlaczone)] -> [znaczniki]"""
    if _WT:
        w = _size()[1]
        args = ['--notags', '--separate-output', '--checklist', pytanie + '\n(spacja = zaznacz / odznacz)',
                '{H}', '{W}', '{L}']
        for t, o, on in pozycje:
            args += [t, _przytnij(o, w - 16), 'ON' if on else 'OFF']
        out = _wt(args)
        return [x for x in out.split('\n') if x]
    print('\n' + pytanie + '\n(podaj numery oddzielone spacją; Enter = zostaw jak jest)')
    for i, (t, o, on) in enumerate(pozycje, 1):
        print('  %2d) [%s] %s' % (i, 'x' if on else ' ', o))
    a = _ask('numery: ').strip()
    if not a:
        return [t for t, _, on in pozycje if on]
    nums = {int(x) for x in a.replace(',', ' ').split() if x.isdigit()}
    return [t for i, (t, _, _) in enumerate(pozycje, 1) if i in nums]


def wybor_jednego(pytanie, pozycje, domyslna=None):
    """pozycje: [(znacznik, opis)] -> znacznik. Zwykłe menu (strzałki + Enter), bieżąca wartość oznaczona."""
    poz = [(t, ('(*) ' if t == domyslna else '( ) ') + o) for t, o in pozycje]
    return menu(pytanie + '\n(strzałki + Enter; (*) = obecny wybór)', poz, domyslna)


def naglowek(t):
    print('\n\033[1;32m▶ %s\033[0m' % t, flush=True)


def blad(t):
    print('\033[1;31mBŁĄD: %s\033[0m' % t, file=sys.stderr, flush=True)


def uwaga(t):
    print('\033[1;33mUWAGA: %s\033[0m' % t, flush=True)
