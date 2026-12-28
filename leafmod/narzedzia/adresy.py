#!/usr/bin/env python3
"""adresy.py - adresy łatek leafmod wyszukiwane na karcie zamiast stałych z X210ECNI.181.

Każde miejsce łatki jest opisane wzorcem (okno kodu z karty .181, `sygnatury.json`): bajty okna
muszą się zgadzać poza polami, które w innej wersji muszą się różnić - przesunięcia skoków i
odwołań do stałych wychodzących poza okno. Stałe, do których okno się odwołuje (mov.l/mov.w
@(disp,PC)), są sprawdzane po ZNACZENIU, a nie po wartości:
  stub   - adres zaślepki importu: w obrazie musi wskazywać zaślepkę tego samego importu (DLL!nazwa)
  str    - adres napisu: musi wskazywać ten sam napis
  zdarz  - numer zdarzenia ScreenState: musi być numerem zdarzenia o tej samej nazwie
  stala  - liczba: musi być równa
  wsk    - inny adres w module (np. funkcja): sprawdzany tylko zakres (słabe)
Okno musi trafić dokładnie raz. Wynik: adresy w przestrzeni modułu na karcie + ocena:
  pewne      - wersja X210ECNI.181 i wszystko jak na karcie, na której robiono łatki
  mozliwe    - inna wersja, ale wszystkie wzorce trafiły jednoznacznie i znaczenia się zgadzają
               (łatka się nałoży; czy działa w aucie - niesprawdzone)
  niemozliwe - któryś wzorzec nie trafił albo trafił kilka razy (łatka zostanie pominięta)

  adresy.py KARTA.img --osm2leaf DIR [--json WYNIK.json]       # raport + adresy
  adresy.py KARTA.img --osm2leaf DIR --generuj sygnatury.json  # z karty wzorcowej (.181)
  adresy.py --selftest KARTA181.img --osm2leaf DIR             # .181: adresy == stałe łatek
"""
import argparse, hashlib, json, os, struct, sys

TU = os.path.dirname(os.path.abspath(__file__))
SYGNATURY = os.path.join(TU, 'sygnatury.json')
IMAGE_A = 0x200000
COPY2 = 0x1e00000
CZYTAJ = 128 << 20
WZORZEC = 'X210ECNI.181'

# Numery zdarzeń znane z innych wersji (OSM2Leaf, ze0_consent): sprawdzenie tablicy nazw zdarzeń.
ZNANE_ZDARZENIA = {
    'X210ECNI.158': {'SK_SCT_AGREE_CLICK': 0x08a4, 'SK_OTH_SCREEN_UNLOCK': 0x088f},
    'X210NBNI.147': {'SK_SCT_AGREE_CLICK': 0x089e, 'SK_OTH_SCREEN_UNLOCK': 0x0889},
    'X210ECNI.181': {'SK_SCT_AGREE_CLICK': 0x08ab, 'SK_OTH_SCREEN_UNLOCK': 0x0896,
                     'SK_HWK_ARRIVE_AREA_CLICK': 0x086a},
}

# Okna wzorców na karcie .181: nazwa -> (moduł, początek, koniec). Opis w leaf_hook.py itd.
OKNA = {
    'vr':        ('ScreenStateCC.dll', 0x02b65b4c, 0x02b65b5c),
    'ev':        ('ScreenStateCC.dll', 0x02b476d0, 0x02b476e2),
    'range':     ('ScreenStateCC.dll', 0x02b6c904, 0x02b6c92c),
    'vrlong':    ('ScreenStateCC.dll', 0x02b65b9c, 0x02b65be4),
    'cave1':     ('ScreenStateCC.dll', 0x02b49cac, 0x02b49e28),
    'cave2':     ('ScreenStateCC.dll', 0x02b49e28, 0x02b49ecc),
    'bvra':      ('BT_MGR.dll', 0x03679a64, 0x03679aa0),
    'unl_dev':   ('Navi.exe', 0x004ecd84, 0x004ecd84),     # zastąpione niżej (lista z card_unlock)
}

def domyslny_osm2leaf():
    """$LEAFMOD_OSM2LEAF, katalog repozytorium, gdy leafmod leży w forku OSM2Leaf, albo ~/leaf/OSM2Leaf."""
    if os.environ.get('LEAFMOD_OSM2LEAF'):
        return os.environ['LEAFMOD_OSM2LEAF']
    gora = os.path.dirname(os.path.dirname(TU))
    if os.path.exists(os.path.join(gora, 'tools', 'cerom.py')):
        return gora
    return os.path.expanduser('~/leaf/OSM2Leaf')


# ---------------------------------------------------------------- SH-4
def pcrel(w, va):
    """(rodzaj, cel, maska_bitów) dla instrukcji odwołującej się względem PC, inaczej None."""
    h = w >> 12
    if h == 0xD:
        return 'movl', (va & ~3) + 4 + (w & 0xff) * 4, 0x00ff
    if h == 0x9:
        return 'movw', va + 4 + (w & 0xff) * 2, 0x00ff
    if (w & 0xff00) == 0xC700:
        return 'mova', (va & ~3) + 4 + (w & 0xff) * 4, 0x00ff
    if h in (0xA, 0xB):
        d = w & 0xfff
        d -= 0x1000 if d & 0x800 else 0
        return 'bra', va + 4 + d * 2, 0x0fff
    if (w & 0xf900) == 0x8900:          # bt bf bt/s bf/s: 1000 1xx1 dddddddd
        d = w & 0xff
        d -= 0x100 if d & 0x80 else 0
        return 'bcc', va + 4 + d * 2, 0x00ff
    return None


# ---------------------------------------------------------------- obraz
class Obraz:
    def __init__(self, path, osm2leaf):
        sys.path.insert(0, os.path.join(osm2leaf, 'tools'))
        import cerom
        self.cerom = cerom
        with open(path, 'rb') as f:
            self.data = f.read(CZYTAJ)
        self.rom = cerom.CERom(self.data, image_start=IMAGE_A + 0x200)
        h = self.data[IMAGE_A:IMAGE_A + 0x80]
        self.wersja = h[0x16:0x30].split(b'\0')[0].decode('ascii', 'replace')
        self.czesc = h[0x50:0x60].split(b'\0')[0].decode('ascii', 'replace')
        self._mod, self._stuby, self._zdarz = {}, {}, {}
        self._eksporty = {}

    def modul(self, name):
        if name in self._mod:
            return self._mod[name]
        m = self.rom.module(name)
        e = self.rom.e32(m)
        secs = list(self.rom.o32(m))
        t = secs[0]
        off = self.rom.va2file(t['dataptr'])
        info = dict(m=m, vbase=e['vbase'], secs=secs, text_va=t['realaddr'], text_off=off,
                    text=self.data[off:off + t['psize']])
        dat = [s for s in secs[1:] if s['flags'] & 0x40] or secs[1:2]
        info['data'] = dat[0] if dat else None
        self._mod[name] = info
        return info

    def off(self, modname, va):
        """Offset na karcie (pierwsza kopia obrazu A) adresu w .text modułu."""
        m = self.modul(modname)
        o = va - m['text_va']
        if not 0 <= o < len(m['text']):
            raise ValueError('%s: 0x%x poza .text' % (modname, va))
        return m['text_off'] + o

    def eksporty(self, dll):
        k = dll.lower()
        if k not in self._eksporty:
            try:
                self._eksporty[k] = {o: n for o, n, _ in self.rom.exports(self.rom.module(dll))}
            except KeyError:
                self._eksporty[k] = {}
        return self._eksporty[k]

    def stuby(self, modname):
        """{'DLL!nazwa': (stub_va, slot_realaddr)} zaślepek importów w .text modułu."""
        if modname in self._stuby:
            return self._stuby[modname]
        m = self.modul(modname)
        slot2nazwa = {}
        for dll, slot_va, name, ordinal in self.rom.imports(m['m']):
            if name is None:
                name = self.eksporty(dll).get(ordinal, '#%d' % ordinal)
            name = name.split('!', 1)[-1]
            rva = slot_va - m['vbase']
            for s in m['secs']:
                if s['rva'] <= rva < s['rva'] + max(s['vsize'], s['psize']):
                    slot2nazwa[s['realaddr'] + rva - s['rva']] = '%s!%s' % (dll.lower(), name)
        out, t, pat, i = {}, m['text'], bytes.fromhex('01d002602b400900'), 0
        while True:
            i = t.find(pat, i)
            if i < 0:
                break
            if i % 2 == 0 and i + 12 <= len(t):
                slot = struct.unpack_from('<I', t, i + 8)[0]
                if slot in slot2nazwa:
                    out.setdefault(slot2nazwa[slot], (m['text_va'] + i, slot))
            i += 2
        self._stuby[modname] = out
        return out

    def napis(self, modname, va):
        m = self.modul(modname)
        o = va - m['text_va']
        if not 0 <= o < len(m['text']):
            return None
        e = m['text'].find(b'\0', o)
        s = m['text'][o:e]
        if 0 < len(s) <= 80 and all(32 <= c < 127 for c in s):
            return s.decode()
        if len(s) == 1 and o % 2 == 0:          # UTF-16
            e = o
            while e + 1 < len(m['text']) and m['text'][e:e + 2] != b'\0\0':
                e += 2
            u = m['text'][o:e]
            try:
                us = u.decode('utf-16le')
                if 0 < len(us) <= 80 and all(32 <= ord(c) < 127 for c in us):
                    return 'U:' + us
            except UnicodeDecodeError:
                pass
        return None

    def zdarzenia(self, modname='ScreenStateCC.dll'):
        """({nazwa: id}, {id: nazwa}, opis) - tablice nazw zdarzeń (SK_*) i stanów z .data ScreenStateCC.
        id = indeks w tablicy wskaźników na nazwy + 3 (tak liczy ScreenState na .181; sprawdzane
        numerami z innych wersji tam, gdzie je znamy)."""
        if modname in self._zdarz:
            return self._zdarz[modname]
        import nk_decomp
        m = self.modul(modname)
        idx = m['secs'].index(m['data'])
        d = nk_decomp.section_bytes(self.data, modname, idx)
        base = m['data']['realaddr']
        t, tva = m['text'], m['text_va']

        def tabela(nazwa):
            k = t.find(nazwa.encode() + b'\0')
            while k >= 0 and k % 4:
                k = t.find(nazwa.encode() + b'\0', k + 1)
            if k < 0:
                return None
            p = d.find(struct.pack('<I', tva + k))
            if p < 0:
                return None
            j = p
            while j >= 4 and tva <= struct.unpack_from('<I', d, j - 4)[0] < tva + len(t):
                j -= 4
            n = 0
            while j + 4 * n + 4 <= len(d) and tva <= struct.unpack_from('<I', d, j + 4 * n)[0] < tva + len(t):
                n += 1
            names = []
            for q in range(n):
                v = struct.unpack_from('<I', d, j + 4 * q)[0] - tva
                names.append(t[v:t.find(b'\0', v)].decode('latin1'))
            return names

        ev = tabela('SK_HWK_ARRIVE_AREA_CLICK') or []
        st = tabela('CWS_INFO_FAVORITE_CHANNEL_LIST_INI') or []
        z = {n: i + 3 for i, n in enumerate(ev) if n}
        s = {n: i for i, n in enumerate(st) if n}
        # stany: na .181 CWS_INFO_FAVORITE_CHANNEL_LIST_INI = 114; przesunięcie wyliczane z AAUXBase=1
        if 'AAUXBase' in s:
            k = 1 - s['AAUXBase']
            s = {n: i + k for n, i in s.items()}
        znane = ZNANE_ZDARZENIA.get(self.wersja, {})
        zgodne = [n for n, v in znane.items() if z.get(n) == v]
        if not ev:
            opis = 'brak tablicy nazw zdarzeń'
        elif znane and len(zgodne) == len(znane):
            opis = 'potwierdzone (%d znanych numerów)' % len(znane)
        elif znane:
            opis = 'NIEZGODNE ze znanymi numerami tej wersji'
        else:
            opis = 'niepotwierdzone (brak znanych numerów dla %s)' % self.wersja
        self._zdarz[modname] = (z, {v: n for n, v in z.items()}, s, opis)
        return self._zdarz[modname]


# ---------------------------------------------------------------- wzorce
def znaczenie(ob, modname, val, rodzaj, porownanie=False):
    """Opis znaczenia stałej (z karty wzorcowej). porownanie: kod porównuje ją z numerem zdarzenia (r5)."""
    m = ob.modul(modname)
    if rodzaj == 'movw':
        nz = ob.zdarzenia()[1].get(val) if modname == 'ScreenStateCC.dll' else None
        if porownanie and nz:
            return ['zdarz', nz]
        return ['w16', val, nz]
    for k, (stub, _) in ob.stuby(modname).items():
        if stub == val:
            return ['stub', k]
    s = ob.napis(modname, val)
    if s is not None:
        return ['str', s]
    for sec in m['secs']:
        if sec['realaddr'] <= val < sec['realaddr'] + max(sec['vsize'], sec['psize']):
            return ['wsk', None]
    return ['stala', val]


def cmp_r5(okno, i, reg):
    """Czy któraś z 3 następnych instrukcji to cmp/eq reg,r5 (porównanie z numerem zdarzenia)."""
    for q in range(i + 2, min(i + 8, len(okno) - 1), 2):
        w = struct.unpack_from('<H', okno, q)[0]
        if (w & 0xF00F) == 0x3000 and {(w >> 8) & 15, (w >> 4) & 15} == {reg, 5}:
            return True
    return False


def generuj(ob, okna):
    out = {'wersja': ob.wersja, 'okna': {}}
    for nazwa, (modname, a, b) in okna.items():
        m = ob.modul(modname)
        t = m['text']
        o0 = a - m['text_va']
        okno = bytearray(t[o0:o0 + (b - a)])
        maska = bytearray(b'\xff' * len(okno))
        odw = []
        for i in range(0, len(okno), 2):
            va = a + i
            w = struct.unpack_from('<H', okno, i)[0]
            r = pcrel(w, va)
            if not r or (i in [x for o in odw for x in o.get('dane', [])]):
                continue
            rodzaj, cel, bm = r
            if a <= cel < b:
                if rodzaj in ('movl', 'movw', 'mova'):
                    dl = 4 if rodzaj == 'movl' else 2
                    k = cel - a
                    val = struct.unpack_from('<I' if dl == 4 else '<H', t, cel - m['text_va'])[0]
                    zn = znaczenie(ob, modname, val, rodzaj, cmp_r5(okno, i, (w >> 8) & 15)) if rodzaj != 'mova' else ['wsk', None]
                    if zn[0] not in ('stala',):
                        for q in range(k, k + dl):
                            maska[q] = 0
                    odw.append({'at': i, 'rodzaj': rodzaj, 'zn': zn, 'dane': list(range(k, k + dl))})
                continue            # skok wewnątrz okna: przesunięcie zostaje (okno przesuwa się w całości)
            maska[i] &= ~(bm & 0xff) & 0xff
            if bm > 0xff:
                maska[i + 1] &= ~(bm >> 8) & 0xff
            if rodzaj in ('movl', 'movw'):
                dl = 4 if rodzaj == 'movl' else 2
                val = struct.unpack_from('<I' if dl == 4 else '<H', t, cel - m['text_va'])[0]
                odw.append({'at': i, 'rodzaj': rodzaj, 'zn': znaczenie(ob, modname, val, rodzaj, cmp_r5(okno, i, (w >> 8) & 15))})
        ks, kl = kotwica(maska)
        out['okna'][nazwa] = {'modul': modname, 'va181': a, 'dl': len(okno), 'maska': bytes(maska).hex(),
                              'kotwica': [ks, bytes(okno[ks:ks + kl]).hex()], 'skrot': skrot(okno, maska),
                              'odw': [{k: v for k, v in o.items() if k != 'dane'} for o in odw]}
    return out


def kotwica(maska):
    """(początek, długość) najdłuższego ciągu bajtów bez maski, najwyżej 16."""
    best, cur, st = (0, 0), 0, 0
    for i, mk in enumerate(bytes(maska) + b'\0'):
        if mk == 0xff:
            if cur == 0:
                st = i
            cur += 1
            if cur > best[1]:
                best = (st, cur)
        else:
            cur = 0
    return best[0], min(best[1], 16)


def skrot(okno, maska):
    """SHA-256 okna po masce: w repozytorium nie ma bajtów kodu, tylko kotwica i ten skrót."""
    return hashlib.sha256(bytes(b & m for b, m in zip(okno, maska))).hexdigest()


def dopasuj(ob, nazwa, wz):
    """-> dict(va, ocena, uwagi) albo dict(va=None, ocena='niemozliwe', powod)."""
    modname = wz['modul']
    try:
        m = ob.modul(modname)
    except KeyError:
        return dict(va=None, ocena='niemozliwe', powod='brak modułu %s' % modname)
    t = m['text']
    maska, dl = bytes.fromhex(wz['maska']), wz['dl']
    ks, kot = wz['kotwica'][0], bytes.fromhex(wz['kotwica'][1])
    if len(kot) < 4:
        return dict(va=None, ocena='niemozliwe', powod='wzorzec bez kotwicy')
    traf, i = [], 0
    while True:
        i = t.find(kot, i)
        if i < 0:
            break
        s = i - ks
        if s >= 0 and s % 2 == 0 and s + dl <= len(t) and skrot(t[s:s + dl], maska) == wz['skrot']:
            traf.append(s)
        i += 1
    traf = sorted(set(traf))
    if not traf:
        return dict(va=None, ocena='niemozliwe', powod='wzorzec nie trafił')
    dobre, powody = [], []
    for s in traf:
        va = m['text_va'] + s
        uwagi, ok = [], True
        for o in wz['odw']:
            w = struct.unpack_from('<H', t, s + o['at'])[0]
            r = pcrel(w, va + o['at'])
            cel = r[1]
            if not m['text_va'] <= cel < m['text_va'] + len(t) - 4:
                ok = False; uwagi.append('stała poza .text'); break
            dl = 4 if o['rodzaj'] == 'movl' else 2
            val = struct.unpack_from('<I' if dl == 4 else '<H', t, cel - m['text_va'])[0]
            rodz, oczek = o['zn'][0], o['zn'][1]
            if rodz == 'w16':
                nz = o['zn'][2]
                if val == oczek:
                    pass
                elif nz and ob.zdarzenia()[0].get(nz) == val:
                    uwagi.append('liczba 0x%x = zdarzenie %s (przenumerowane)' % (val, nz))
                else:
                    ok = False; uwagi.append('liczba 0x%x != 0x%x' % (val, oczek)); break
                continue
            if rodz == 'stub':
                st = ob.stuby(modname).get(oczek)
                if not st or st[0] != val:
                    ok = False; uwagi.append('import %s: zła zaślepka' % oczek); break
            elif rodz == 'str':
                if ob.napis(modname, val) != oczek:
                    ok = False; uwagi.append('napis %r: inny' % oczek); break
            elif rodz == 'zdarz':
                z = ob.zdarzenia()[0]
                if z.get(oczek) != val:
                    ok = False; uwagi.append('zdarzenie %s: %s' % (oczek, 'inny numer' if oczek in z else 'brak')); break
                uwagi.append('zdarzenie %s = 0x%x' % (oczek, val))
            elif rodz == 'stala':
                if val != oczek:
                    ok = False; uwagi.append('stała 0x%x != 0x%x' % (val, oczek)); break
            elif rodz == 'wsk':
                uwagi.append('wskaźnik sprawdzony tylko co do zakresu')
        if ok:
            dobre.append((va, uwagi))
        else:
            powody += uwagi
    if len(dobre) != 1:
        return dict(va=None, ocena='niemozliwe',
                    powod='wzorzec trafił %d razy' % len(dobre) if dobre else 'znaczenia stałych się nie zgadzają: ' + '; '.join(sorted(set(powody))[:3]))
    va, uwagi = dobre[0]
    pewne = ob.wersja == WZORZEC and va == wz['va181']
    return dict(va=va, ocena='pewne' if pewne else 'mozliwe', uwagi=uwagi)


# ---------------------------------------------------------------- wynik: adresy łatek
def lit(ob, modname, va):
    """Adres stałej, z której ładuje instrukcja mov.l/mov.w pod va."""
    m = ob.modul(modname)
    w = struct.unpack_from('<H', m['text'], va - m['text_va'])[0]
    return pcrel(w, va)[1]


def word(ob, modname, va, n=4):
    m = ob.modul(modname)
    return struct.unpack_from('<I' if n == 4 else '<H', m['text'], va - m['text_va'])[0]


def bajty(ob, modname, va, n):
    m = ob.modul(modname)
    return m['text'][va - m['text_va']:va - m['text_va'] + n].hex()


def rozwiaz(ob, wz=None):
    """Adresy dla leaf_hook.py / bt_bvra.py / card_unlock.py + oceny funkcji."""
    wz = wz or json.load(open(SYGNATURY))
    okna = {n: dopasuj(ob, n, w) for n, w in wz['okna'].items()}
    A = {'wersja': ob.wersja, 'czesc': ob.czesc, 'okna': okna}
    V = {n: o['va'] for n, o in okna.items()}
    SS = 'ScreenStateCC.dll'
    try:
        s = ob.modul(SS)
        A['SEC_VA'], A['SEC_OFF'] = s['text_va'], s['text_off']
        st = ob.stuby(SS)
        # coredll.dll nie leży w obrazie A na karcie; jego numery eksportów są stałe w Windows CE 5
        # (plik .def SDK), LoadLibraryW = 528
        ll = st.get('coredll.dll!LoadLibraryW') or st.get('coredll.dll!#528')
        evh = st.get('screenstate.dll!?EventHandler@StateContext@ScreenState@HCXFC@@QAAXH@Z')
        A['LL_STUB'] = ll[0] if ll else None
        if evh:
            A['EVH_STUB'], A['EVH_IAT'] = evh
            A['THUNK_POOL'] = evh[0] + 8
        dsec = s['data']
        if dsec:
            koniec = dsec['realaddr'] + dsec['vsize']
            strona = (koniec + 0xfff) & ~0xfff
            A['AUTO_FLAG'] = strona - 0x10 if strona - 0x10 >= koniec else None
    except KeyError:
        pass
    if V.get('vr'):
        a = V['vr']
        A['vr'] = dict(ins=a + 8, pool=lit(ob, SS, a + 4))
        A['vr']['pool_old'] = word(ob, SS, A['vr']['pool'])
        A['vr']['ins_old'] = bajty(ob, SS, a + 8, 2)
    if V.get('ev'):
        a = V['ev']
        A['ev'] = dict(ins=a + 8, pool=lit(ob, SS, a + 4))
        A['ev']['pool_old'] = word(ob, SS, A['ev']['pool'])
        A['ev']['ins_old'] = bajty(ob, SS, a + 8, 2)
    if V.get('range'):
        a = V['range']
        A['range'] = dict(ins=a + 0x10, pool=lit(ob, SS, a + 0x0c), jsr=a + 0x22)
        A['range']['pool_old'] = word(ob, SS, A['range']['pool'])
        A['range']['ins_old'], A['range']['jsr_old'] = bajty(ob, SS, a + 0x10, 2), bajty(ob, SS, a + 0x22, 2)
    if V.get('vrlong'):
        a = V['vrlong']
        slot = lit(ob, SS, a + 0x24)                     # mov.w 0x161 -> początek pary 0x161/0x15f
        # "return 1" funkcji: pierwszy pełny epilog (mov #1,r2; mov r2,r0; add #16,r15; zdjęcie pr, r13..r8;
        # rts) w 0x100 bajtów przed blokiem - ten sam, co wybrany ręcznie na .181
        tt, tva = ob.modul(SS)['text'], ob.modul(SS)['text_va']
        k = tt.find(bytes.fromhex('01e22360107f264ff66df66cf66bf66af6690b00f668'), a - tva - 0x100, a - tva)
        ep = tva + k if k >= 0 and k % 2 == 0 else None
        if slot % 4 or not ep:
            okna['vrlong'] = dict(va=None, ocena='niemozliwe', powod='układ bloku TALK długo inny niż na .181')
        else:
            A['vrlong'] = dict(ins=a + 6, slot=slot, epilog=ep, old=ob.modul(SS)['text'][a + 6 - ob.modul(SS)['text_va']:][:10].hex(),
                               slot_old=ob.modul(SS)['text'][slot - ob.modul(SS)['text_va']:][:4].hex())
    if V.get('cave1'):
        A['CAVE1'], A['CAVE1_FAB'] = V['cave1'], bajty(ob, SS, V['cave1'], 0x17c)
    if V.get('cave2'):
        A['CAVE2'], A['CAVE2_FAB'] = V['cave2'], bajty(ob, SS, V['cave2'], 0xa4)
    if V.get('bvra'):
        m = ob.modul('BT_MGR.dll')
        A['BVRA_OFF'] = m['text_off'] + (V['bvra'] - m['text_va'])
        A['BVRA_VA0'] = V['bvra']
    # Navi.exe: odblokowanie karty z menu
    nv = {k: V.get(k) for k in ('unl_dsk', 'unl_chk', 'unl_tst', 'unl_fmt')}
    if all(nv.values()):
        A['unlock'] = dict(dsk=nv['unl_dsk'], chk=nv['unl_chk'], tst=nv['unl_tst'], fmt=nv['unl_fmt'])
        m = ob.modul('Navi.exe')
        A['unlock']['obase'] = m['text_off'] - IMAGE_A - m['text_va']
    # zdarzenia ScreenState
    try:
        z, _, stany, opis = ob.zdarzenia()
        A['zdarzenia_opis'] = opis
        A['zdarzenia'] = {n: z.get(n) for n in (
            'SK_HWK_VR_SHORT_PRESS', 'SK_HWK_VR_LONG_PRESS', 'SK_HWK_ARRIVE_AREA_CLICK', 'SK_HWK_EV_CLICK',
            'SK_HWK_MAP_CLICK', 'SK_SCT_SELF_DIAGNOSTIC_MENU_CLICK', 'SK_SCT_FAVORITE_LIST_CLICK',
            'SK_SCT_AGREE_CLICK', 'SK_OTH_SCREEN_UNLOCK',
            'CAMERA_CC_ITR_VIDEO_SCREEN_ON_REAR', 'CAMERA_CC_ITR_VIDEO_SCREEN_OFF_REAR',
            'SK_SCT_CHARGING_STATION_CLICK', 'SK_SCT_CHARGE_SPOT_SHOW_CLICK', 'SK_SCT_WEATHER_CLICK',
            'HVAC_CC_ITR_AC_OFF_OPE', 'HVAC_CC_ITR_STATUS_CHANGE_OPE', 'TIMEOUT_IMP_HVAC_AC_TURN', 'TIMEOUT_IMP_HVAC_TURN_OFF')}
        A['stany'] = {n: stany.get(n) for n in ('CWS_INFO_FAVORITE_CHANNEL_LIST_INI',)}
    except Exception as e:          # brak OSM2Leaf nk_decomp albo inny układ .data
        A['zdarzenia_opis'] = 'nie odczytano tablicy nazw zdarzeń ScreenStateCC (%s)' % type(e).__name__
        A['zdarzenia_blad'] = str(e)[:300]
        A['zdarzenia'], A['stany'] = {}, {}
    A['funkcje'] = oceny(A)
    return A


# Funkcje leafmod -> potrzebne okna / adresy
FUNKCJE = {
    'przyciski':  ('Przyciski TALK krótko / ZE / niebieski', ['cave1'], ['LL_STUB', 'SEC_VA']),
    'vr':         ('TALK krótko', ['vr', 'cave1'], []),
    'ev':         ('ZERO EMISSION', ['ev', 'cave1'], []),
    'range':      ('niebieski przycisk', ['range', 'cave1'], []),
    'vrlong':     ('TALK przytrzymany', ['vrlong', 'cave2'], []),
    'auto':       ('autostart (alerty z HA)', ['cave2'], ['EVH_IAT', 'THUNK_POOL', 'AUTO_FLAG', 'LL_STUB']),
    'asystent':   ('łatka BT_MGR (asystent)', ['bvra'], []),
    'odblokowanie': ('odblokowanie karty z menu', ['unl_dsk', 'unl_chk', 'unl_tst', 'unl_fmt'], []),
    'zdarzenia':  ('numery zdarzeń dla programów pod przyciskami', [], []),
}


def oceny(A):
    out = {}
    for f, (opis, okna, adr) in FUNKCJE.items():
        if f == 'zdarzenia':
            o = A.get('zdarzenia_opis', '')
            ev = A.get('zdarzenia') or {}
            if o.startswith('potwierdzone') and A['wersja'] == WZORZEC:
                out[f] = ('pewne', o)
            elif o.startswith('potwierdzone') or o.startswith('niepotwierdzone'):
                out[f] = ('mozliwe' if any(ev.values()) else 'niemozliwe', o)
            else:
                out[f] = ('niemozliwe', o)
            continue
        braki = [a for a in adr if not A.get(a)]
        oc = [A['okna'].get(w, dict(ocena='niemozliwe', powod='brak wzorca')) for w in okna]
        if braki:
            out[f] = ('niemozliwe', 'nie znaleziono: ' + ', '.join(braki))
        elif any(o['ocena'] == 'niemozliwe' for o in oc):
            p = [w + ': ' + o.get('powod', '') for w, o in zip(okna, oc) if o['ocena'] == 'niemozliwe']
            out[f] = ('niemozliwe', '; '.join(p))
        elif f == 'vrlong' and not A.get('vrlong'):
            out[f] = ('niemozliwe', A['okna']['vrlong'].get('powod', 'układ bloku inny'))
        elif all(o['ocena'] == 'pewne' for o in oc):
            out[f] = ('pewne', 'karta %s, wszystkie miejsca jak na karcie wzorcowej' % A['wersja'])
        else:
            out[f] = ('mozliwe', 'inna wersja (%s): wszystkie wzorce trafiły jednoznacznie, w aucie niesprawdzone' % A['wersja'])
    return out


def raport(A):
    znak = {'pewne': '✓', 'mozliwe': '?', 'niemozliwe': '✗'}
    lines = ['karta: %s (%s)' % (A['wersja'], A['czesc'])]
    for f, (oc, opis) in A['funkcje'].items():
        lines.append('  %s %-48s %-10s %s' % (znak[oc], FUNKCJE[f][0], oc, opis))
    return '\n'.join(lines)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('karta', nargs='?')
    ap.add_argument('--osm2leaf', default=domyslny_osm2leaf())
    ap.add_argument('--json')
    ap.add_argument('--generuj')
    ap.add_argument('--selftest')
    a = ap.parse_args()
    if a.generuj:
        ob = Obraz(a.karta, a.osm2leaf)
        okna = dict(OKNA)
        okna.pop('unl_dev')
        import card_unlock as CU
        for k, (va, fab, _, _) in zip(('unl_dsk', 'unl_chk', 'unl_tst', 'unl_fmt'), CU.EDITS):
            if k == 'unl_dsk':
                continue
            okna[k] = ('Navi.exe', va - 0x10, va + 0x10 if k != 'unl_fmt' else va + 0x2a)   # fmt: do celu bra
        wz = generuj(ob, okna)
        # napis DSK8: w Navi.exe - wzorcem jest sam napis (UTF-16) z otoczeniem
        m = ob.modul('Navi.exe')
        dva = CU.EDITS[0][0]
        o = dva - m['text_va']
        wz['okna']['unl_dsk'] = {'modul': 'Navi.exe', 'va181': dva, 'dl': 12, 'maska': 'ff' * 12,
                                  'kotwica': [0, m['text'][o:o + 12].hex()], 'skrot': skrot(m['text'][o:o + 12], b'\xff' * 12),
                                  'odw': []}
        json.dump(wz, open(a.generuj, 'w'), indent=1)
        print('zapisano %s (%d okien, z %s)' % (a.generuj, len(wz['okna']), ob.wersja))
        return 0
    if a.selftest:
        return selftest(a.selftest, a.osm2leaf)
    ob = Obraz(a.karta, a.osm2leaf)
    A = rozwiaz(ob)
    print(raport(A))
    if a.json:
        json.dump(A, open(a.json, 'w'), indent=1, default=str)
    return 0


def selftest(img, osm2leaf):
    """Na karcie .181 wszystkie adresy muszą być dokładnie stałymi z łatek."""
    sys.path.insert(0, TU)
    import leaf_hook as LH, bt_bvra as BB, card_unlock as CU
    ob = Obraz(img, osm2leaf)
    A = rozwiaz(ob)
    exp = {
        'SEC_VA': LH.SEC_VA, 'SEC_OFF': LH.SEC_OFF, 'LL_STUB': LH.LL_STUB, 'EVH_IAT': LH.EVH_IAT,
        'THUNK_POOL': LH.THUNK_POOL, 'AUTO_FLAG': LH.AUTO_FLAG, 'CAVE2': LH.CAVE2, 'CAVE1': 0x02b49cac,
        ('vr', 'ins'): 0x02b65b54, ('vr', 'pool'): 0x02b65e18, ('vr', 'pool_old'): 0x02ac4a00,
        ('ev', 'ins'): 0x02b476d8, ('ev', 'pool'): 0x02b4772c, ('ev', 'pool_old'): 0x02ae6fb0,
        ('range', 'ins'): 0x02b6c914, ('range', 'pool'): 0x02b6cb9c, ('range', 'pool_old'): 0x02acfe48,
        ('range', 'jsr'): 0x02b6c926,
        ('vrlong', 'ins'): 0x02b65ba2, ('vrlong', 'slot'): 0x02b65be0, ('vrlong', 'epilog'): 0x02b65b12,
        'BVRA_VA0': 0x03679a64, 'BVRA_OFF': 0x006edc88 - 0x24,
        ('unlock', 'dsk'): CU.EDITS[0][0], ('unlock', 'chk'): CU.EDITS[1][0] - 0x10, ('unlock', 'tst'): CU.EDITS[2][0] - 0x10,
        ('unlock', 'fmt'): CU.EDITS[3][0] - 0x10, ('unlock', 'obase'): CU.OBASE,
    }
    bad = 0
    for k, v in exp.items():
        got = A.get(k) if isinstance(k, str) else (A.get(k[0]) or {}).get(k[1])
        ok = got == v
        bad += not ok
        print('%s %-22s 0x%x %s' % ('ok ' if ok else 'ZLE', k, v, '' if ok else '(jest %s)' % (hex(got) if isinstance(got, int) else got)))
    z = A['zdarzenia']
    for n, v in (('SK_HWK_ARRIVE_AREA_CLICK', 0x86a), ('SK_SCT_FAVORITE_LIST_CLICK', 0x9b2),
                 ('SK_SCT_SELF_DIAGNOSTIC_MENU_CLICK', 0xbaf), ('SK_SCT_AGREE_CLICK', 0x8ab),
                 ('SK_SCT_CHARGING_STATION_CLICK', 0x91e), ('SK_SCT_CHARGE_SPOT_SHOW_CLICK', 0x91b),
                 ('SK_SCT_WEATHER_CLICK', 0xc17)):
        ok = z.get(n) == v
        bad += not ok
        print('%s %-34s 0x%x' % ('ok ' if ok else 'ZLE', n, v))
    ok = A['stany'].get('CWS_INFO_FAVORITE_CHANNEL_LIST_INI') == 114
    bad += not ok
    print('%s CWS_INFO_FAVORITE_CHANNEL_LIST_INI 114 (jest %s)' % ('ok ' if ok else 'ZLE', A['stany'].get('CWS_INFO_FAVORITE_CHANNEL_LIST_INI')))
    print(raport(A))
    for f, (oc, _) in A['funkcje'].items():
        if oc != 'pewne':
            bad += 1
            print('ZLE: %s nie jest "pewne" na karcie wzorcowej' % f)
    print('selftest: %s' % ('OK' if not bad else '%d błędów' % bad))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
