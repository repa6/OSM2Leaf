"""Budowa obrazu karty: zestaw map -> przyciski -> łatki -> obraz (+ nagranie)."""
import filecmp
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import time

from . import konf as K
from . import mapy
from . import srodowisko as S
from . import ui
from . import zgodnosc as ZG

# ---------------------------------------------------------------- przyciski

PRZYCISKI = [
    # znacznik, opis, zdarzenie ScreenState (do przełączania ekranu baterii)
    ('vr', 'TALK krótko (na ekranie mapy)', 0x878),
    ('vrlong', 'TALK przytrzymany (na ekranie mapy)', 0x877),
    ('range', 'Niebieski przycisk zasięgu (kierownica)', 0x86a),
    ('ev', 'ZERO EMISSION (panel)', 0x871),
]
AKCJE = [
    ('fabryczne', 'FABRYCZNE'),
    ('bateria', 'Ekran baterii + rejestrator CAN'),
    ('ladowarki', 'Ładowarki w pobliżu (katalog stacji na karcie, bez HA i internetu)'),
    ('kanal', 'Kanał CARWINGS (ulubiony nr ...)'),
    ('asystent', 'Asystent głosowy telefonu (Siri / Google) - TEST'),
    ('serwis', 'Menu serwisowe (System Diagnostic Menu)'),
    ('modem', 'Sonda modemu TCU i internetu (do testów)'),
    ('sonda', 'Sonda diagnostyczna BT/USB (do testów)'),
    ('obd', 'Sonda adaptera OBD przez Bluetooth: wyszukiwanie, PIN-y, ELM327 (do testów)'),
    ('doom', 'DOOM (wersja shareware, sterowanie dotykiem; tylko na postoju)'),
]
DLL = {'bateria': 'wb_leafspy.dll', 'ladowarki': 'wb_ladowarki.dll', 'kanal': 'wb_kanal.dll', 'sonda': 'wb_sonda.dll', 'asystent': 'wb_asystent.dll',
       'serwis': 'wb_zdarzenie.dll', 'modem': 'wb_modem.dll', 'doom': 'wb_doom.dll', 'obd': 'wb_obd.dll'}
PINY_OBD = '1234,0000,6789,1111'
NAZWA_ZLACZ = {'chademo': 'CHAdeMO', 'ccs': 'CCS', 'ac': 'AC gniazdo Type 2 (własny kabel)',
               'ac_t1': 'AC z kablem Type 1', 'ac_t2_kabel': 'AC z kablem Type 2 (nie do Leafa ZE0)'}
PARAM_TXT = {'serwis': '0x872,0xbaf'}     # zdarzenia ScreenState: MAP, potem SK_SCT_SELF_DIAGNOSTIC_MENU_CLICK
KROTKO = {'vr': 'TALK krótko (mapa)', 'vrlong': 'TALK przytrzymany (mapa)', 'range': 'niebieski (kierownica)',
          'ev': 'ZERO EMISSION (panel)'}
FABRYCZNIE = {'vr': 'rozpoznawanie mowy', 'vrlong': 'komunikat', 'range': 'pokazuje zasięg', 'ev': 'menu Zero Emission'}


def opis_akcji(a):
    if not a or a.get('akcja', 'fabryczne') == 'fabryczne':
        return 'FABRYCZNE'
    if a['akcja'] == 'kanal':
        return 'kanał CARWINGS nr %s' % a.get('nr', '?')
    if a['akcja'] == 'bateria':
        return 'ekran baterii'
    if a['akcja'] == 'ladowarki':
        z = a.get('zlacza') or []
        return 'ładowarki w pobliżu (%s)' % (', '.join(NAZWA_ZLACZ[x] for x in z) if z else 'wszystkie złącza')
    if a['akcja'] == 'sonda':
        return 'sonda diagnostyczna'
    if a['akcja'] == 'asystent':
        return 'asystent głosowy (test)'
    if a['akcja'] == 'serwis':
        return 'menu serwisowe'
    if a['akcja'] == 'modem':
        return 'sonda modemu'
    if a['akcja'] == 'obd':
        return 'sonda OBD (%s)' % (a.get('adres') or 'tylko wyszukiwanie')
    if a['akcja'] == 'doom':
        return 'DOOM'
    return dict(AKCJE)[a['akcja']]


def przydziel(przyc):
    """{przycisk: {akcja,..}} -> (sloty {wb|wb2|wb3: (akcja, parametr)}, site1, site2) albo SystemExit z opisem."""
    act = {k: v for k, v in przyc.items() if v and v.get('akcja', 'fabryczne') != 'fabryczne'}
    bat = [k for k, v in act.items() if v['akcja'] == 'bateria']
    if len(bat) > 1:
        raise ValueError('ekran baterii może być pod jednym przyciskiem (jest pod: %s)' % ', '.join(bat))
    lad = [k for k, v in act.items() if v['akcja'] == 'ladowarki']
    if len(lad) > 1:
        raise ValueError('ekran ładowarek może być pod jednym przyciskiem (jest pod: %s)' % ', '.join(lad))
    if 'vrlong' in bat + lad:
        raise ValueError('ekran baterii i ładowarek nie mogą być pod TALK przytrzymanym '
                         '(ten przycisk nie przełącza ekranu)')
    ev = dict((k, e) for k, _, e in PRZYCISKI)

    def klucz(k):
        v = act[k]
        if v['akcja'] == 'kanal':
            return ('kanal', int(v['nr']))
        if v['akcja'] in ('bateria', 'ladowarki'):
            return (v['akcja'], ev[k])
        return (v['akcja'], 0)
    sloty, site1, site2 = {}, [], []
    if 'vrlong' in act:
        sloty['wb3'] = klucz('vrlong')
    inne = [k for k in ('vr', 'range', 'ev') if k in act]
    grupy = []
    for k in inne:
        g = klucz(k)
        if g not in grupy:
            grupy.append(g)
    if len(grupy) > 2:
        raise ValueError('przyciski TALK krótko / niebieski / ZE mogą mieć najwyżej dwie RÓŻNE funkcje '
                         '(ograniczenie łatki: dwa miejsca na DLL), a mają %d' % len(grupy))
    for k in inne:
        i = grupy.index(klucz(k))
        (site1 if i == 0 else site2).append(k)
        sloty['wb' if i == 0 else 'wb2'] = klucz(k)
    return sloty, site1, site2


def wybor_zlaczy(stare):
    stare = stare or ['chademo', 'ac', 'ac_t1']
    return ui.wybor_wielu('Które złącza domyślnie pokazywać na ekranie ładowarek? (nic = wszystkie; na ekranie można je przełączać)\n'
                          'Leaf ZE0 ładuje się z CHAdeMO i z AC: gniazdo Type 2 z własnym kablem Type 2-Type 1\n'
                          'albo słupek z kablem Type 1. Kabel Type 2 przypięty do słupka do Leafa nie pasuje.',
                          [(k, NAZWA_ZLACZ[k], k in stare) for k in ('chademo', 'ccs', 'ac', 'ac_t1', 'ac_t2_kabel')])


def menu_przyciski(plan, Z):
    przyc = plan.setdefault('przyciski', {})
    dostepne = [k for k, _, _ in PRZYCISKI if ZG.ocena(Z, 'btn:' + k)[0] in ('pewne', 'mozliwe')]
    for k in list(przyc):
        if k not in dostepne:
            przyc.pop(k)
    if not dostepne:
        ui.info('Na tej karcie (%s) nie da się podpiąć funkcji pod przyciski:\n\n%s\n\n'
                'Wszystkie przyciski zostają FABRYCZNE.' % (Z['wersja'], '\n'.join(
                    '  ✗ %s: %s' % (KROTKO[k], ZG.ocena(Z, 'btn:' + k)[1]) for k, _, _ in PRZYCISKI)))
        plan['przyciski'] = {}
        return
    while True:
        def etykieta(k):
            oc = ZG.ocena(Z, 'btn:' + k)[0]
            if oc == 'niemozliwe':
                return '%-28s [NIEDOSTĘPNY na tej karcie]' % KROTKO[k]
            o = opis_akcji(przyc.get(k))
            o = o if o != 'FABRYCZNE' else '[FABRYCZNE: ' + FABRYCZNIE[k] + ']'
            return '%-28s %s%s' % (KROTKO[k], o, '  (? niesprawdzone na %s)' % Z['wersja'] if oc == 'mozliwe' else '')
        poz = [(k, etykieta(k)) for k, o, _ in PRZYCISKI]
        poz += [('dalej', '>> Dalej: łatki niezwiązane z przyciskami')]
        w = ui.menu('Przyciski. Wybierz przycisk, żeby zmienić jego funkcję (FABRYCZNE = jak w oryginale).', poz, 'dalej')
        if w == 'dalej':
            try:
                przydziel(przyc)
                return
            except ValueError as e:
                ui.info('Tak się nie da: %s' % e)
                continue
        if w not in dostepne:
            ui.info('%s: nie da się na tej karcie.\n\n%s' % (KROTKO[w], ZG.ocena(Z, 'btn:' + w)[1]))
            continue
        cur = (przyc.get(w) or {}).get('akcja', 'fabryczne')
        akcje = []
        for k, o in AKCJE:
            oc = 'pewne' if k == 'fabryczne' else ZG.ocena(Z, 'akcja:' + k)[0]
            if oc == 'niemozliwe':
                continue
            akcje.append((k, o + ('  (? niesprawdzone na %s)' % Z['wersja'] if oc == 'mozliwe' else '')))
        a = ui.wybor_jednego('Funkcja przycisku: %s' % dict((k, o) for k, o, _ in PRZYCISKI)[w], akcje,
                             cur if cur in dict(akcje) else 'fabryczne')
        if a != 'fabryczne':
            potrzebne = ['btn:' + w, 'akcja:' + a]
            if any(ZG.ocena(Z, k)[0] == 'mozliwe' for k in potrzebne):
                ZG.zatwierdz(Z, plan, potrzebne)
                if not all(ZG.dozwolone(Z, plan, k) for k in potrzebne):
                    ui.info('Bez zgody - %s zostaje FABRYCZNY.' % KROTKO[w])
                    przyc.pop(w, None)
                    continue
        if a == 'kanal':
            nr = ui.tekst('Numer kanału na liście ulubionych CARWINGS (Information > Favourite Channels), 1-99:',
                          str((przyc.get(w) or {}).get('nr', 3)))
            if not nr.isdigit() or not 1 <= int(nr) <= 99:
                ui.info('Numer musi być od 1 do 99.')
                continue
            przyc[w] = {'akcja': 'kanal', 'nr': int(nr)}
        elif a == 'ladowarki':
            przyc[w] = {'akcja': 'ladowarki', 'zlacza': wybor_zlaczy((przyc.get(w) or {}).get('zlacza'))}
        elif a == 'obd':
            st = przyc.get(w) or {}
            ad = ui.tekst('Adres Bluetooth adaptera OBD, np. 00:1D:A5:68:98:8B\n'
                          '(puste = tylko wyszukiwanie; adres pokaże też log z wyszukiwania):', st.get('adres', '')).strip().upper()
            if ad and not re.fullmatch(r'[0-9A-F]{2}([:-]?[0-9A-F]{2}){5}', ad):
                ui.info('Adres to 12 cyfr szesnastkowych, np. 00:1D:A5:68:98:8B.')
                continue
            if ad:
                ad = ':'.join(re.findall(r'[0-9A-F]{2}', ad))
            piny = ui.tekst('PIN-y do sprawdzenia po przecinku:', st.get('piny', PINY_OBD)).replace(' ', '')
            if not re.fullmatch(r'[0-9A-Za-z]{1,16}(,[0-9A-Za-z]{1,16}){0,7}', piny):
                ui.info('Najwyżej 8 PIN-ów po przecinku, każdy do 16 znaków.')
                continue
            przyc[w] = {'akcja': 'obd', 'adres': ad, 'piny': piny}
        else:
            przyc[w] = {'akcja': a}


# ---------------------------------------------------------------- łatki

LATKI = [
    # znacznik, opis, domyślnie
    ('zgoda', 'Bez ekranu zgody "OK" przy starcie', True),
    ('lektor', 'Polski lektor w miejscu włoskiego (głos wybierzesz w następnym kroku)', True),
    ('lektor_en', 'Polski lektor także w miejscu angielskiego (angielskie menu + polski głos)', False),
    ('ikony', 'Ikony sieci na mapie (Orlen, BP, Biedronka, Żabka, IKEA, McDonald\'s...)', True),
    ('stacje', 'Stacje paliw zawsze widoczne na mapie', True),
    ('radary_canard', 'Fotoradary tylko z listy CANARD (zamiast wszystkich z OSM, wśród których są stare i niepewne)', False),
    ('poi_nazwy', 'Polskie nazwy kategorii POI (APTEKA, STACJA PALIW… zamiast włoskich FARMACIA…)', True),
    ('poi', 'Wyszukiwarka POI z wybranych kategorii (apteki, Żabka, Action…; potrzebny zestaw map zbudowany w leafmod)', False),
    ('znacznik', 'Leaf (widok z góry) jako znacznik auta', True),
    ('odblokowanie', 'Odblokowanie karty z menu (Ustawienia > Inne, zamiast formatu slotu A)', True),
    ('samoblokada', 'Samoblokada karty do auta (raz, w trybie aktualizacji z menu serwisowego)', True),
    ('alerty', 'Alerty z Home Assistanta (startują same, pasek u góry ekranu; dane w leafmod-dane/alerty.json)', False),
    ('zegar', 'Zegar z GPS bez błędu 2007 (timery ładowania i klimatyzacji; tylko w RAM, z karty)', False),
    ('ladowarki_menu', 'Ładowarki w pobliżu zamiast fabrycznego wyszukiwania (Cel > Stacja ładowania i ZE > Stacje w pobliżu)', False),
    ('bateria_start', 'Stan baterii jako ekran domyślny (po uruchomieniu zamiast mapy; MAPA albo „Zamknij” go chowa)', False),
    ('logi_menu', 'Wyślij logi do HA: Informacje > LeafMod (zamiast Informacje o ruchu > Pogoda; klucz z alerty.json)', False),
]
SKORKI = [
    ('fabryczna', 'Fabryczna (bez zmian)', None),
    ('polska', 'Polskie menu, kolory fabryczne', 'pl.skd'),
    ('oliwka', 'Polskie menu, oliwkowa płaska skórka', 'oliwka.skd'),
    ('grafit', 'Polskie menu, grafitowa płaska skórka', 'grafit.skd'),
]
ANIMACJE = [('fabryczna', 'Fabryczna (Zero Emission)', None), ('auto', 'Leaf z boku (rysunek auta, oliwkowa)', 'leaf_auto.001'),
            ('liscie', 'Liść (spokojna, oliwkowa)', 'liscie.001'),
            ('wiedzma', 'Wiedźma', 'wiedzma.001'), ('howdare', 'How dare you… (transparent, zmiana nastawienia)', 'howdare.001'), ('rysunek', 'Z własnego rysunku kreskowego (PNG)', None)]


def _sciezka_png(p):
    p = p.strip().strip('"').strip("'")
    if len(p) > 2 and p[1] == ':' or p.startswith('\\\\'):
        from . import nagraj
        p = nagraj.winpath_u(p)
    return os.path.expanduser(p)


def menu_rysunek(lt):
    """Wybór rysunku, poziomu detali i napisów; robi podgląd GIF. Zwraca False gdy anulowano."""
    from . import animacja as A
    r = lt.get('rysunek', {})
    while True:
        p = ui.tekst('Ścieżka do rysunku PNG (ciemne linie na jasnym tle, widok z boku;\n'
                     'można wkleić ścieżkę Windows, np. C:\\Users\\...\\leaf.png):', r.get('zrodlo', ''))
        if not p:
            return False
        png = _sciezka_png(p)
        if os.path.isfile(png):
            break
        ui.info('Nie ma pliku: %s' % png)
    det = ui.wybor_jednego('Poziom detali rysunku:', A.DETALE, r.get('detal', '0.6'))
    napis = ui.tekst('Duży napis pod rysunkiem (- = bez napisu):', r.get('napis') or 'LEAF').strip()
    podpis = ui.tekst('Mały podpis (- = bez podpisu):', r.get('podpis') or 'ZERO EMISSION').strip()
    napis = '' if napis == '-' else napis
    podpis = '' if podpis == '-' else podpis
    r = {'zrodlo': p, 'plik': A.zachowaj(png), 'detal': det, 'napis': napis, 'podpis': podpis}
    gif = os.path.join(K.DANE, 'podglad_animacji.gif')
    ui.naglowek('podgląd animacji')
    A.podglad(r['plik'], gif, detal=det, napis=napis, podpis=podpis)
    gdzie = gif
    kw = K.ustawienia().get('kopia_windows')
    if kw and os.path.isdir(kw):
        gdzie = os.path.join(kw, 'podglad_animacji.gif')
        shutil.copyfile(gif, gdzie)
    try:
        from . import nagraj
        w = nagraj.winpath(gdzie)
        subprocess.run(['explorer.exe', w], capture_output=True, timeout=10)
    except Exception:
        w = gdzie
    lt['rysunek'] = r
    return ui.tak_nie('Podgląd: %s\n(otworzy się w Windows, jeśli się da)\n\nUżyć tej animacji?' % w)



def klucz_latki(k):
    return 'latka:' + ('lektor' if k == 'lektor_en' else k)


def menu_latki(plan, Z):
    lt = plan.setdefault('latki', {})
    poz, pominiete = [], []
    for k, o, d in LATKI:
        oc, op = ZG.ocena(Z, klucz_latki(k))
        if oc in ('niemozliwe', 'juz'):
            pominiete.append('  %s %s: %s' % (ZG.ZNAK[oc], o, op))
            lt[k] = False
            continue
        domysl = lt.get(k, d) if oc == 'pewne' else ZG.dozwolone(Z, plan, klucz_latki(k)) and lt.get(k, d)
        poz.append((k, o + ('  (? niesprawdzone na %s)' % Z['wersja'] if oc == 'mozliwe' else ''), domysl))
    if pominiete:
        ui.info('Tych łatek na tej karcie nie będzie:\n\n' + '\n'.join(pominiete))
    wyb = ui.wybor_wielu('Łatki (spacja zaznacza/odznacza):', poz)
    for k, _, _ in poz:
        lt[k] = k in wyb
    if lt.get('lektor_en') and not lt.get('lektor'):
        lt['lektor'] = True
    if lt.get('ladowarki_menu'):
        lt['ladowarki_zlacza'] = wybor_zlaczy(lt.get('ladowarki_zlacza'))
    if lt.get('poi'):
        _kreator_poi(lt)
    if lt.get('znacznik'):
        lt['znacznik_kolor'] = ui.wybor_jednego('Znacznik auta:', [
            ('czarny', 'Leaf ZE0, czarny (duże reflektory, klapka ładowania, jasny obrys)'),
            ('zielony', 'zielony Leaf z OSM2Leaf (dawny)')], lt.get('znacznik_kolor', 'czarny'))
    if lt.get('lektor'):
        lt['lektor_paczka'] = ui.wybor_jednego('Lektor (paczki robi i importuje narzedzia/lektor.py, zobacz docs/pl/lektor.md):',
                                               paczki_lektora(), lt.get('lektor_paczka', 'piper-gosia'))
    mozl = sorted({klucz_latki(k) for k, _, _ in poz if lt.get(k) and ZG.ocena(Z, klucz_latki(k))[0] == 'mozliwe'})
    if mozl:
        ZG.zatwierdz(Z, plan, mozl)
        for k, _, _ in poz:
            if lt.get(k) and not ZG.dozwolone(Z, plan, klucz_latki(k)):
                lt[k] = False
    sk = [s for s in SKORKI if s[0] == 'fabryczna' or ZG.ocena(Z, 'latka:skorka')[0] == 'pewne']
    if len(sk) > 1:
        lt['skorka'] = ui.wybor_jednego('Skórka i język menu:', [(k, o) for k, o, _ in sk], lt.get('skorka', 'oliwka'))
    else:
        lt['skorka'] = 'fabryczna'
        ui.info('Skórka zostaje bez zmian (polskie menu niedostępne): %s' % ZG.ocena(Z, 'latka:skorka')[1])
    while True:
        lt['animacja'] = ui.wybor_jednego('Animacja startowa:', [(k, o) for k, o, _ in ANIMACJE], lt.get('animacja', 'wiedzma'))
        if lt['animacja'] != 'rysunek' or menu_rysunek(lt):
            break
    if lt['animacja'] != 'fabryczna' and ZG.ocena(Z, 'latka:animacja')[0] == 'mozliwe':
        ZG.zatwierdz(Z, plan, ['latka:animacja'])
        if not ZG.dozwolone(Z, plan, 'latka:animacja'):
            lt['animacja'] = 'fabryczna'


# ---------------------------------------------------------------- plany

def migruj(plan):
    """0.5.0 miał samoblokadę jako akcję przycisku ('zablokuj'); w trybie normalnym nie mogła
    zadziałać (radio nie czyta karty bez hasła), od 0.5.1 to łatka obrazu B. Przycisk wraca do
    fabrycznej funkcji, a łatka się włącza."""
    zm = False
    for k, a in list((plan.get('przyciski') or {}).items()):
        if (a or {}).get('akcja') == 'zablokuj':
            plan['przyciski'][k] = {'akcja': 'fabryczne'}
            plan.setdefault('latki', {})['samoblokada'] = True
            zm = True
    if zm:
        ui.uwaga('plan miał samoblokadę pod przyciskiem (0.5.0): przycisk wraca do fabrycznej funkcji, '
                 'samoblokada jest teraz łatką obrazu B (tryb aktualizacji)')
    return zm


def plan_plik(nazwa):
    return os.path.join(K.PLANY, K.slug(nazwa) + '.json')


def wszystkie_plany():
    return [K.wczytaj_json(p) for p in sorted(glob.glob(os.path.join(K.PLANY, '*.json')))]


def podsumowanie(plan):
    z = plan.get('zestaw')
    out = ['Karta: %s' % plan['nazwa'],
           'Mapa: %s' % (z if z else 'z oryginalnej karty (bez przebudowy)'), '', 'Przyciski:']
    for k, o, _ in PRZYCISKI:
        out.append('  %-40s %s' % (o, opis_akcji(plan.get('przyciski', {}).get(k))))
    lt = plan.get('latki', {})
    out += ['', 'Łatki:'] + ['  [%s] %s' % ('x' if lt.get(k) else ' ', o) for k, o, _ in LATKI]
    if lt.get('lektor'):
        out.append('  lektor: %s' % dict(paczki_lektora()).get(lt.get('lektor_paczka', PACZKA_PIPER),
                                                              '%s (paczki nie ma - będzie Piper)' % lt.get('lektor_paczka')))
    out.append('  skórka: %s' % dict((k, o) for k, o, _ in SKORKI)[lt.get('skorka', 'fabryczna')])
    out.append('  animacja: %s' % dict((k, o) for k, o, _ in ANIMACJE)[lt.get('animacja', 'fabryczna')])
    if lt.get('animacja') == 'rysunek' and lt.get('rysunek'):
        out.append('    rysunek: %s (detale %s)' % (os.path.basename(lt['rysunek'].get('zrodlo', '')), lt['rysunek'].get('detal')))
    return '\n'.join(out)


# ---------------------------------------------------------------- budowa

def _zrodlo(plan):
    z = plan.get('zestaw')
    if not z:
        return S.baza_ok()
    zz = K.wczytaj_json(mapy.plik(z))
    if not zz:
        raise SystemExit('nie ma zestawu map "%s"' % z)
    img = mapy.obraz(zz)
    if not os.path.exists(img):
        raise SystemExit('zestaw "%s" nie jest zbudowany (brak %s) - zbuduj go w menu Mapy' % (zz['nazwa'], img))
    if os.path.getsize(img) < 1e9 or not S.mbr_ok(img):
        raise SystemExit('obraz mapy %s jest uszkodzony albo niepełny - zbuduj zestaw jeszcze raz' % img)
    return img


def info_karty(img):
    """co da się zrobić na tej karcie (stara forma, zostaje dla zgodności; kreator używa ZG.sprawdz)"""
    zg = subprocess.run([sys.executable, K.narzedzie('ze0_consent_181.py'), 'patch', img, '--dry-run'],
                        capture_output=True, text=True)
    juz = zg.returncode != 0 and subprocess.run([sys.executable, K.narzedzie('ze0_consent_181.py'), 'verify', img],
                                                 capture_output=True, text=True).returncode == 0
    try:
        sk = S.skorka_sha(img) == S.SKORKA_181
    except Exception:
        sk = False
    return {'przyciski': S.czy_181(img), 'zgoda': zg.returncode == 0, 'zgoda_juz': juz, 'skorka': sk}


def _ol():
    return K.ustawienia()['osm2leaf']


def _olt(n):
    return os.path.join(_ol(), 'tools', n)


def skn_put(img, skn):
    sys.path.insert(0, os.path.join(_ol(), 'tools'))
    import skin_recolour as R
    cur, chain, data_off, clus = R.card_skn(img)
    if skn.endswith('.skd'):          # różnica względem fabrycznej skórki z tej karty (bez plików Nissana w paczce)
        sys.path.insert(0, os.path.dirname(K.narzedzie('skn_delta.py')))
        import skn_delta
        try:
            new = skn_delta.naloz(cur, open(skn, 'rb').read())
        except ValueError as e:
            raise SystemExit('skórka: %s' % e)
    else:
        new = open(skn, 'rb').read()
    if len(cur) != len(new):
        raise SystemExit('inna skórka na karcie (%d B, a %s ma %d B)' % (len(cur), skn, len(new)))
    R.write_back(img, new, chain, data_off, clus)
    if R.card_skn(img)[0] != new:
        raise SystemExit('po zapisie skórka na karcie różni się od %s' % skn)
    print('  ✓ skórka zapisana')


PACZKA_PIPER = 'piper-gosia'


def paczki_lektora():
    """[(nazwa, opis)] do wyboru w kreatorze: Piper z kreatora i paczki z ~/leaf/lektory."""
    out = [(PACZKA_PIPER, 'Piper, głos gosia (darmowy, nagrywa się sam przy budowie)')]
    for j in sorted(glob.glob(os.path.join(K.LEAF, 'lektory', '*', 'lektor.json'))):
        d = os.path.dirname(j)
        try:
            o = K.wczytaj_json(j)
        except Exception:
            o = {}
        n = len(glob.glob(os.path.join(d, '[0-9][0-9][0-9].wav')))
        out.append((os.path.basename(d), '%s (%d klipów%s)' % (o.get('opis') or os.path.basename(d), n,
                                                                ', reszta z Pipera' if n < 559 else '')))
    return out


def _lektor(img, log, en, paczka=PACZKA_PIPER):
    w = os.path.join(K.LEAF, 'work-pl-ui')
    os.makedirs(w, exist_ok=True)
    off = S.partycja_fat(img)
    env = dict(os.environ, MTOOLS_SKIP_CHECK='1')
    for f in ('GID/SBE00000.GID', 'TTS/TBE00000.TTS', 'VR/VBE00000.AGM'):
        K.run(['mcopy', '-o', '-n', '-i', '%s@@%d' % (img, off), '::SPEECH/BE/' + f, os.path.join(w, os.path.basename(f))],
              log=log, env=env, opis='odczyt %s' % os.path.basename(f))
    tsv = os.path.join(w, 'teksty-pl.tsv')     # voice-pl.tsv z OSM2Leaf + poprawki leafmod (bez żartów)
    wiersze = {}
    for src in (os.path.join(_ol(), 'skins', 'polish-ui', 'voice-pl.tsv'), K.zasob('teksty', 'lektor-poprawki.tsv')):
        for l in open(src, encoding='utf-8'):
            f = l.rstrip('\n').split('\t')
            if f[0].isdigit() and len(f) >= 3 and (f[2] or src.endswith('voice-pl.tsv')):
                wiersze[int(f[0])] = f[:3] if src.endswith('voice-pl.tsv') else [f[0], wiersze.get(int(f[0]), f)[1], f[2]]
    with open(tsv, 'w', encoding='utf-8') as fo:
        fo.write('# sound\tenglish\tpolish\n')
        for k in sorted(wiersze):
            fo.write('\t'.join(wiersze[k]) + '\n')
    wavs = os.path.join(w, 'wavs')
    pdir = os.path.join(K.LEAF, 'lektory', paczka) if paczka and paczka != PACZKA_PIPER else None
    if pdir and not os.path.isdir(pdir):
        ui.uwaga('paczki lektora %s nie ma (%s) - lektor z Pipera' % (paczka, pdir))
        pdir = None
    tk = [int(l.split('\t')[0]) for l in open(tsv, encoding='utf-8')
          if l[:1].isdigit() and len(l.rstrip('\n').split('\t')) > 2 and l.rstrip('\n').split('\t')[2]]
    pelna = bool(pdir) and all(os.path.exists(os.path.join(pdir, '%03d.wav' % k)) for k in tk)
    vp = sys.executable                   # gid_voice.py build to sama biblioteka standardowa
    if not pelna and not glob.glob(os.path.join(wavs, '*.wav')):
        venv = os.path.join(w, 'venv')    # Piper potrzebny tylko do syntezy brakujących klipów
        if not os.path.exists(os.path.join(venv, 'bin', 'piper')):
            K.run(['uv', 'venv', '-q', venv], log=log, opis='środowisko Piper')
            K.run(['uv', 'pip', 'install', '-q', '--python', os.path.join(venv, 'bin', 'python'), 'piper-tts'], log=log, opis='instalacja Piper (raz)')
        model = os.path.join(w, 'pl_PL-gosia-medium.onnx')
        base = 'https://huggingface.co/rhasspy/piper-voices/resolve/main/pl/pl_PL/gosia/medium'
        for f, u in ((model, base + '/pl_PL-gosia-medium.onnx'), (model + '.json', base + '/pl_PL-gosia-medium.onnx.json')):
            if not os.path.exists(f):
                K.run(['wget', '-q', '-O', f, u], log=log, opis='pobieranie głosu %s' % os.path.basename(f))
        K.run([os.path.join(venv, 'bin', 'python'), _olt('gid_voice.py'), 'synth', '--tsv', tsv, '--model', model, '-o', wavs,
               '--length-scale', '0.95', '--piper', os.path.join(venv, 'bin', 'piper')], log=log,
              opis='synteza komunikatów (raz, kilka minut)')
    if pdir:                              # paczka nad nagraniami Pipera (brakujące klipy z Pipera)
        razem = os.path.join(w, 'wavs-karta')
        shutil.rmtree(razem, ignore_errors=True)
        os.makedirs(razem)
        for d in ([] if pelna else [wavs]) + [pdir]:
            for f in os.listdir(d):
                if f[:3].isdigit() and f.endswith('.wav'):
                    shutil.copy2(os.path.join(d, f), os.path.join(razem, f))
        wavs = razem
        print('  lektor: paczka %s%s' % (paczka, '' if pelna else ' + brakujące klipy z Pipera'))
    pasmo = os.path.join(w, 'wavs-pasmo')       # bez 5-11 kHz: radio ich nie gra, a psuły ADPCM (stuknięcia)
    shutil.rmtree(pasmo, ignore_errors=True)
    K.py(K.narzedzie('lektor.py'), 'pasmo', wavs, '-o', pasmo, log=log, opis='filtr pasma klipów')
    wavs = pasmo
    K.run([vp, _olt('gid_voice.py'), 'build', os.path.join(w, 'SBE00000.GID'), '--tsv', tsv, '--wav-dir', wavs,
           '-o', os.path.join(w, 'SIT00000.GID'), '--rename', 'IT'], log=log, opis='pakiet komunikatów (IT)')
    K.py(_olt('speech_swap.py'), 'rename', os.path.join(w, 'TBE00000.TTS'), '--src', 'BE', '--dst', 'IT', '-o',
         os.path.join(w, 'TIT00000.TTS'), log=log, opis='TTS nazw ulic')
    K.py(_olt('speech_swap.py'), 'rename', os.path.join(w, 'VBE00000.AGM'), '--src', 'BE', '--dst', 'IT', '-o',
         os.path.join(w, 'VIT00000.AGM'), log=log, opis='rozpoznawanie mowy')
    pliki = [('SPEECH/IT/GID/SIT00000.GID', 'SIT00000.GID'), ('SPEECH/IT/TTS/TIT00000.TTS', 'TIT00000.TTS'),
             ('SPEECH/IT/VR/VIT00000.AGM', 'VIT00000.AGM')]
    if en:
        K.run([vp, _olt('gid_voice.py'), 'build', os.path.join(w, 'SBE00000.GID'), '--tsv', tsv, '--wav-dir', wavs,
               '-o', os.path.join(w, 'SBE00000.pl.GID')], log=log, opis='pakiet komunikatów (EN)')
        pliki.append(('SPEECH/BE/GID/SBE00000.GID', 'SBE00000.pl.GID'))
    for dst, src in pliki:
        K.py(_olt('imgpatch.py'), '--image', img, '--file', dst, '--from', os.path.join(w, src), '--allow-resize', log=log,
             opis='zapis %s' % os.path.basename(dst))
        K.py(_olt('imgpatch.py'), '--image', img, '--file', dst, '--from', os.path.join(w, src), '--verify', log=log,
             opis='kontrola %s' % os.path.basename(dst))


def _ikony(img, log):
    w = os.path.join(K.KARTY, 'tmp')
    os.makedirs(w, exist_ok=True)
    off = S.partycja_fat(img)
    env = dict(os.environ, MTOOLS_SKIP_CHECK='1')
    fab, pl = os.path.join(w, 'BICON001.factory.DAT'), os.path.join(w, 'BICON001.pl.DAT')
    K.run(['mcopy', '-o', '-n', '-i', '%s@@%d' % (img, off), '::BICON001/BICON001.DAT', fab], log=log, env=env, opis='odczyt ikon')
    K.py(_olt('bicon_badges.py'), 'write', fab, pl, '--list',
         os.path.join(_ol(), 'skins', 'green-grid', 'chain-badges', 'bicon-pl.txt'), log=log, opis='nowe ikony')
    K.py(_olt('imgpatch.py'), '--image', img, '--file', 'BICON001/BICON001.DAT', '--from', pl, log=log, opis='zapis ikon')
    K.py(_olt('imgpatch.py'), '--image', img, '--file', 'BICON001/BICON001.DAT', '--from', pl, '--verify', log=log, opis='kontrola ikon')


ZNACZNIK = r'''
import sys,os,struct
sys.path.insert(0,os.path.join(sys.argv[2],'tools'))
import rom_png as P
d=P.load(sys.argv[1]); P.check_copies(d)
tab=P.pngs(d,P.COPIES[0])
src=os.path.join(sys.argv[2],'skins','green-grid','car-leaf')
files={int(f[:-4]):open(os.path.join(src,f),'rb').read() for f in os.listdir(src) if f.endswith('.png')}
cars={i for i,(o,l,w,h) in enumerate(tab) if (w,h) in ((95,95),(95,56))}
bad=[i for i,b in files.items() if i>=len(tab) or struct.unpack_from('>II',b,16)!=tab[i][2:4]]
if bad or not cars<=set(files):
    print('numeracja obrazków inna niż oczekiwana (%d niezgodnych, %d strzałek bez pliku)'%(len(bad),len(cars-set(files)))); sys.exit(3)
print('numeracja zgodna: %d strzałek'%len(cars))
'''


def _znacznik(img, log, kolor='czarny'):
    kod, _ = K.run([sys.executable, '-c', ZNACZNIK, img, _ol()], log=log, check=False, opis='sprawdzenie numeracji')
    if kod:
        ui.uwaga('znacznik Leaf pominięty: obrazki strzałki na tej karcie są inne')
        return
    src = os.path.join(_ol(), 'skins', 'green-grid', 'car-leaf')
    if kolor == 'czarny':
        # czarny Leaf ZE0 (narzedzia/znacznik): obrazki dopasowane do miejsca strzałek na tej karcie
        src = os.path.join(K.KARTY, 'tmp', 'znacznik-czarny')
        kod, _ = K.py(K.narzedzie(os.path.join('znacznik', 'gen_ze0.py')), _ol(), img, src, log=log, check=False,
                      opis='obrazki znacznika')
        if kod:
            ui.uwaga('czarny znacznik nie mieści się na tej karcie - zostaje zielony')
            src = os.path.join(_ol(), 'skins', 'green-grid', 'car-leaf')
    K.py(_olt('rom_png.py'), img, 'replace', src, '--write', log=log, opis='zapis znacznika')


def _animacja(img, plik, log):
    zap = os.path.join(K.DANE, 'animacja_oryginalna.001')
    if not os.path.exists(zap):
        K.py(_olt('opng.py'), 'card', img, '--save', zap, log=log, opis='kopia oryginalnej animacji')
    K.py(_olt('opng.py'), 'card', img, '--write', plik, log=log, opis='zapis animacji')
    chk = os.path.join(K.KARTY, 'tmp', 'anim_check.001')
    os.makedirs(os.path.dirname(chk), exist_ok=True)
    K.py(_olt('opng.py'), 'card', img, '--save', chk, log=log, opis='kontrola animacji')
    if not filecmp.cmp(chk, plik, shallow=False):
        raise SystemExit('animacja na karcie różni się od %s' % plik)


def _przyciski(img, plan, log, Z):
    przyc = {}
    for k, v in (plan.get('przyciski') or {}).items():
        if not v or v.get('akcja', 'fabryczne') == 'fabryczne':
            continue
        if ZG.dozwolone(Z, plan, 'btn:' + k) and ZG.dozwolone(Z, plan, 'akcja:' + v['akcja']):
            przyc[k] = v
        else:
            ui.uwaga('%s: pominięty (%s)' % (KROTKO[k], ZG.ocena(Z, 'btn:' + k)[1]
                     if not ZG.dozwolone(Z, plan, 'btn:' + k) else ZG.ocena(Z, 'akcja:' + v['akcja'])[1]))
    sloty, s1, s2 = przydziel(przyc)
    if not sloty:
        print('wszystkie przyciski fabryczne')
        return
    tmp = os.path.join(K.KARTY, 'tmp')
    os.makedirs(tmp, exist_ok=True)
    sites = s1 + s2 + (['vrlong'] if 'wb3' in sloty else [])
    A = Z['adresy']
    zd, st = A.get('zdarzenia') or {}, A.get('stany') or {}
    args = [K.narzedzie('leaf_hook.py'), img, '--adresy', Z['adresy_json'], '--site', ','.join(sites)]
    if s2:
        args += ['--site2', ','.join(s2)]
    flag = {'wb': '--dll', 'wb2': '--dll2', 'wb3': '--dll3'}
    for slot, (akcja, par) in sloty.items():
        args += [flag[slot], K.zasob('dll', DLL[akcja])]
        if akcja in ('kanal', 'bateria', 'ladowarki') or akcja in PARAM_TXT:
            txt = os.path.join(tmp, slot.upper() + '.TXT')
            if akcja == 'kanal':
                p = '%d,%d,0x%x' % (par, st['CWS_INFO_FAVORITE_CHANNEL_LIST_INI'], zd['SK_SCT_FAVORITE_LIST_CLICK'])
            elif akcja in ('bateria', 'ladowarki'):
                # zdarzenie własnego przycisku, slot IAT, kamera cofania, przyciski drugiego ekranu na P5
                # (bateria <-> ładowarki): ich naciśnięcie chowa ten ekran, żeby oba nie walczyły o płaszczyznę
                wlasny = [k for k, v in przyc.items() if v.get('akcja') == akcja][0]
                drugi = 'ladowarki' if akcja == 'bateria' else 'bateria'
                inne = [zd[ZG.PRZYCISK_ZDARZENIE[k]] for k, v in przyc.items() if v.get('akcja') == drugi]
                if akcja == 'bateria' and (plan.get('latki') or {}).get('ladowarki_menu'):
                    inne += _menu_ladowarek(zd)
                p = ','.join('0x%x' % x for x in [zd[ZG.PRZYCISK_ZDARZENIE[wlasny]], A['EVH_IAT'],
                                                   zd.get('CAMERA_CC_ITR_VIDEO_SCREEN_ON_REAR') or 0,
                                                   zd.get('CAMERA_CC_ITR_VIDEO_SCREEN_OFF_REAR') or 0] + (inne + [0, 0, 0])[:3]
                             + (_klawisze(zd) + [0] + _komunikaty(zd) if akcja == 'bateria' else []))
            elif akcja == 'serwis':
                p = '0x%x,0x%x' % (zd['SK_HWK_MAP_CLICK'], zd['SK_SCT_SELF_DIAGNOSTIC_MENU_CLICK'])
            else:
                p = PARAM_TXT[akcja]
            with open(txt, 'w') as f:
                f.write(p + '\r\n')
            args += ['--put', '%s.TXT=%s' % (slot.upper(), txt)]
    obd = [v for v in przyc.values() if (v or {}).get('akcja') == 'obd']
    if obd:
        # sonda OBD: adres adaptera i PIN-y w \SystemSD\WBOBD.TXT (bez adresu: tylko wyszukiwanie)
        txt = os.path.join(tmp, 'WBOBD.TXT')
        with open(txt, 'w') as f:
            f.write('%s\r\n%s\r\n' % (obd[0].get('adres') or '-', obd[0].get('piny') or PINY_OBD))
        args += ['--put', 'WBOBD.TXT=%s' % txt]
    K.py(*args, log=log, opis='łatka przycisków i programy na karcie')
    if any(a == 'doom' for a, _ in sloty.values()):
        _doom(img, log)
    lad = [v for v in przyc.values() if v.get('akcja') == 'ladowarki']
    if lad and not (plan.get('latki') or {}).get('ladowarki_menu'):      # przy menu katalog robi autostart
        _ladowarki(img, log, lad[0].get('zlacza') or [], plan)
    if any(a == 'asystent' for a, _ in sloty.values()):
        K.py(K.narzedzie('bt_bvra.py'), img, '--adresy', Z['adresy_json'], log=log, opis='łatka BT_MGR: AT+BVRA=1 (asystent)')
        K.py(K.narzedzie('bt_bvra.py'), img, '--adresy', Z['adresy_json'], '--check', log=log, opis='kontrola łatki BT_MGR')
    K.py(K.narzedzie('leaf_hook.py'), img, '--adresy', Z['adresy_json'], '--check', '--site', ','.join(sites), *(['--site2', ','.join(s2)] if s2 else []),
         log=log, opis='kontrola przycisków')


# kafelki MAPAL001 nad Polską: B<lat*1,5 hex>R0<100-lon hex>R, każdy 5⅓° x 8° (48-53⅓ i 53⅓-58⅔ N, 12-20 i 20-28 E)
KAFLE_PL = ('B48R050R', 'B48R058R', 'B50R050R', 'B50R058R')


def _radary(img, log):
    """fotoradary w kafelkach Polski tylko z listy CANARD (zasoby/radary/canard.txt, narzedzia/radary.py)"""
    from . import mapy
    w = os.path.join(K.KARTY, 'tmp', 'radary')
    shutil.rmtree(w, ignore_errors=True)
    os.makedirs(os.path.join(w, 'we')); os.makedirs(os.path.join(w, 'wy'))
    mapy.granice()
    gran = os.path.join(K.OSM, 'PL-granice.geojson')
    off = S.partycja_fat(img)
    env = dict(os.environ, MTOOLS_SKIP_CHECK='1')
    jest = subprocess.run(['mdir', '-b', '-i', '%s@@%d' % (img, off), '::MAPAL001'], capture_output=True, text=True,
                          env=env).stdout.upper()
    for c in [c for c in KAFLE_PL if c + '.DAT' in jest]:
        K.run(['mcopy', '-o', '-n', '-i', '%s@@%d' % (img, off), '::MAPAL001/%s.DAT' % c, os.path.join(w, 'we', c + '.DAT')],
              log=log, env=env, opis='odczyt kafelka %s' % c)
    repo = K.ustawienia()['osm2clarion']
    K.run(['uv', 'run', 'python', K.narzedzie('radary.py'), K.zasob('radary', 'canard.txt'), gran,
           os.path.join(w, 'we'), os.path.join(w, 'wy'), '--raport', os.path.join(w, 'radary.json')],
          log=log, cwd=repo, env=dict(os.environ, PYTHONPATH=os.path.join(repo, 'tools')), opis='radary CANARD w kafelkach')
    for f in sorted(os.listdir(os.path.join(w, 'wy'))):
        src = os.path.join(w, 'wy', f)
        K.py(_olt('imgpatch.py'), '--image', img, '--file', 'MAPAL001/' + f, '--from', src, '--allow-resize', log=log,
             opis='zapis %s' % f)
        K.py(_olt('imgpatch.py'), '--image', img, '--file', 'MAPAL001/' + f, '--from', src, '--verify', log=log,
             opis='kontrola %s' % f)


def _kategorie_poi(plik=None):
    """[(id, kod, domyślnie, nazwa)] z pliku kategorii (narzedzia/poi.py --lista)"""
    r = subprocess.run([sys.executable, K.narzedzie('poi.py'), '--lista', 'x', 'y'] +
                       (['--kategorie', plik] if plik else []), capture_output=True, text=True)
    if r.returncode:
        raise SystemExit('plik kategorii POI: %s' % (r.stderr.strip() or r.stdout.strip()))
    out = []
    for l in r.stdout.splitlines():
        i, k, d, n = l.split('\t', 3)
        out.append((i, int(k), d == '1', n))
    return out


def _kreator_poi(lt):
    plik = lt.get('poi_plik') or ''
    if ui.tak_nie('Własny plik kategorii POI (tryb zaawansowany, format jak zasoby/poi/kategorie.toml)?', bool(plik)):
        plik = ui.tekst('Ścieżka pliku .toml:', plik).strip()
        if re.match(r'^[A-Za-z]:[\\/]', plik):          # ścieżka Windows -> WSL
            plik = '/mnt/%s/%s' % (plik[0].lower(), plik[3:].replace('\\', '/'))
        if not os.path.exists(plik):
            ui.uwaga('nie ma pliku %s - zostają kategorie domyślne' % plik)
            plik = ''
    else:
        plik = ''
    lt['poi_plik'] = plik
    kat = _kategorie_poi(plik or None)
    byly = lt.get('poi_kategorie')
    poz = [(i, '%s (kod %d)' % (n, k), (i in byly) if byly is not None else d) for i, k, d, n in kat]
    lt['poi_kategorie'] = ui.wybor_wielu('Kategorie wyszukiwarki POI (lista w radiu: Cel > POI):', poz)


def _poi(img, log, plan, lt):
    """POINT kraju z wybranych kategorii: narzedzia/poi.py + build_point.py osm2clarion na plikach
    roboczych zestawu map, wpisane do obrazu karty (fatedit + drstr_refresh)."""
    from . import mapy
    z = K.wczytaj_json(mapy.plik(plan['zestaw'])) if plan.get('zestaw') else None
    if not z:
        ui.uwaga('POI: plan nie ma zestawu map z leafmod - zostaje wyszukiwarka z karty')
        return
    work = os.path.join(K.PRACA, z['slug'])
    prof = os.path.join(work, 'profiles', 'profil.toml')
    tiles = [os.path.join(work, 'MAPAL001', c + '.DAT') for c in z['komorki']]
    tiles = [t for t in tiles if os.path.exists(t)]
    if not os.path.exists(prof) or not tiles:
        ui.uwaga('POI: brak plików roboczych zestawu %s (%s) - zbuduj mapę jeszcze raz' % (z['slug'], work))
        return
    u = K.ustawienia()
    repo = u['osm2clarion']
    w = os.path.join(K.KARTY, 'tmp', 'poi')
    shutil.rmtree(w, ignore_errors=True)
    os.makedirs(w)
    pois = os.path.join(w, 'pois.json')
    env = dict(os.environ, PYTHONPATH=os.path.join(repo, 'tools'))
    kat = lt.get('poi_kategorie')
    K.run(['uv', 'run', 'python', K.narzedzie('poi.py'), mapy.pbf(mapy.kraj_z(z)), pois] +
          (['--kategorie', lt['poi_plik']] if lt.get('poi_plik') else []) +
          (['--tylko', ','.join(kat)] if kat else []), log=log, cwd=repo, env=env, opis='POI z OSM')
    extra = []
    if os.path.exists(os.path.join(work, 'icode', 'card.json')):
        extra += ['--icode', os.path.join(work, 'icode')]
    if os.path.exists(os.path.join(work, 'addr', 'street_ladders.json')):
        extra += ['--streets', os.path.join(work, 'addr', 'street_ladders.json')]
    out = os.path.join(w, 'point')
    K.run(['uv', 'run', 'python', os.path.join(repo, 'tools', 'addr', 'build_point.py'), out,
           '--profile', prof, '--card', u['baza'], '--pois', pois, *extra, '--tiles', *tiles],
          log=log, cwd=repo, opis='wyszukiwarka POI (build_point)')
    m = K.wczytaj_json(os.path.join(out, 'card.json'))
    K.run(['uv', 'run', 'python', os.path.join(repo, 'tools', 'fatedit.py'), img, '--write',
           *['%s=%s' % (p.replace('/', ':'), os.path.join(out, n)) for p, n in m['files'].items()]],
          log=log, cwd=repo, opis='zapis POI na kartę')
    K.run(['uv', 'run', 'python', os.path.join(repo, 'tools', 'drstr_refresh.py'), img,
           *['%s=%d' % e for e in sorted(m['index'].items())]], log=log, cwd=repo, opis='indeks plików karty')
    K.run(['uv', 'run', 'python', os.path.join(repo, 'tools', 'point_resolve.py'), img, '--only',
           os.path.basename(next(iter(m['index'])).split(':')[1])], log=log, cwd=repo, check=False,
          opis='kontrola POI')


def _poi_nazwy(img, log):
    """polskie nazwy kategorii POI we włoskiej ramce słownika POI: REFER001/ICADM001.DAT i plik
    Polski ICADM021.DAT (narzedzia/icadm_pl.py)"""
    w = os.path.join(K.KARTY, 'tmp', 'icadm')
    shutil.rmtree(w, ignore_errors=True)
    os.makedirs(w)
    off = S.partycja_fat(img)
    env = dict(os.environ, MTOOLS_SKIP_CHECK='1')
    wy = os.path.join(w, 'pl')
    repo = K.ustawienia()['osm2clarion']
    zapis, rozm = [], []
    for nazwa in ('ICADM001', 'ICADM021'):
        ok = True
        for e in ('cmp', 'ind'):
            r = subprocess.run(['mcopy', '-o', '-n', '-i', '%s@@%d' % (img, off), '::REFER001/%s.DAT.%s' % (nazwa, e),
                                os.path.join(w, '%s.DAT.%s' % (nazwa, e))], env=env, capture_output=True)
            ok = ok and r.returncode == 0
        if not ok:
            continue
        K.py(K.narzedzie('icadm_pl.py'), os.path.join(w, nazwa + '.DAT.cmp'), os.path.join(w, nazwa + '.DAT.ind'), wy,
             log=log, opis='polskie nazwy kategorii POI (%s)' % nazwa)
        zapis += ['REFER001:%s.DAT.%s=%s' % (nazwa, e, os.path.join(wy, '%s.DAT.%s' % (nazwa, e))) for e in ('cmp', 'ind')]
        rozm.append('REFER001:%s.DAT=%s' % (nazwa, open(os.path.join(wy, nazwa + '.rozmiar')).read().strip()))
    if not zapis:
        ui.uwaga('na karcie nie ma słownika POI (REFER001/ICADM001) - pominięte')
        return
    K.run(['uv', 'run', 'python', os.path.join(repo, 'tools', 'fatedit.py'), img, '--write', *zapis], log=log, cwd=repo,
          opis='zapis słownika POI')
    K.run(['uv', 'run', 'python', os.path.join(repo, 'tools', 'drstr_refresh.py'), img, *rozm], log=log, cwd=repo,
          opis='indeks plików karty')


def _kraj_planu(plan):
    z = K.wczytaj_json(mapy.plik(plan['zestaw'])) if (plan or {}).get('zestaw') else None
    return mapy.kraj_z(z or {})


def _ladowarki_osm(log, kraj):
    """Stacje z wyciągu OSM kraju mapy (ten sam plik .osm.pbf co mapa) -> leafmod-dane/ladowarki-XX/osm.json.
    Liczone od nowa tylko, gdy wyciąg jest nowszy niż poprzedni wynik."""
    pbf = mapy.pbf(kraj)
    if not os.path.exists(pbf):
        pbf = mapy.pobierz_osm(pytaj=False, kraj=kraj)
    kat = os.path.join(K.DANE, 'ladowarki-%s' % kraj['iso2'])
    os.makedirs(kat, exist_ok=True)
    js = os.path.join(kat, 'osm.json')
    if not os.path.exists(js) or os.path.getmtime(js) < os.path.getmtime(pbf):
        K.run(['uv', 'run', 'python', K.narzedzie('ladowarki.py'), 'osm', pbf, '-o', js], log=log,
              cwd=K.ustawienia()['osm2clarion'], opis='stacje ładowania z OSM (%s)' % kraj['nazwa'], zywo=True)
        with open(os.path.join(kat, 'pobrano.txt'), 'w') as f:    # data katalogu = data wyciągu OSM
            f.write(time.strftime('%Y-%m-%d', time.localtime(os.path.getmtime(pbf))) + '\n')
    return kat, js


def _ladowarki(img, log, zlacza, plan=None):
    """\\SystemSD\\WBLAD.BIN: katalog stacji dla ekranu ładowarek. Polska: EIPA + Elocity, pobierane raz dziennie
    do leafmod-dane/ladowarki (bez internetu zostaje ostatni pobrany katalog). Inny kraj mapy: stacje
    z OpenStreetMap z wyciągu tego kraju (bez cen i stanu na żywo)."""
    kraj = _kraj_planu(plan)
    if kraj['iso2'] != 'PL':
        _ladowarki_kraj(img, log, zlacza, kraj)
        return
    kat = os.path.join(K.DANE, 'ladowarki')
    try:
        swieze = time.time() - os.path.getmtime(os.path.join(kat, 'pobrano.txt')) < 86400
    except OSError:
        swieze = False
    if not swieze:
        kod, _ = K.py(K.narzedzie('ladowarki.py'), 'pobierz', '--katalog', kat, log=log, check=False,
                      opis='pobieranie stacji (EIPA + Elocity, kilka minut)', zywo=True)
        if kod:
            if not os.path.exists(os.path.join(kat, 'datex_energy.xml')):
                raise SystemExit('ładowarki: nie udało się pobrać katalogu stacji, a wcześniejszego nie ma (zobacz log)')
            ui.uwaga('ładowarki: pobieranie nie wyszło, na kartę idzie katalog pobrany wcześniej')
    plik = os.path.join(K.KARTY, 'tmp', 'WBLAD.BIN')
    os.makedirs(os.path.dirname(plik), exist_ok=True)
    K.py(K.narzedzie('ladowarki.py'), 'zbuduj', '-o', plik, '--katalog', kat, '--zlacza', ','.join(zlacza),
         log=log, opis='katalog stacji na kartę', zywo=True)
    im, env = _wblad_na_karte(img, log, plik)
    # klucz API portalu Elocity (jest w stronie zaplac.elo.city): radio pyta Elocity o stan na żywo
    kl = os.path.join(K.KARTY, 'tmp', 'WBLAD.KEY')
    kod, _ = K.py(K.narzedzie('ladowarki.py'), 'klucz', '-o', kl, log=log, check=False, opis='klucz Elocity (stan na żywo)')
    if kod or not os.path.exists(kl):
        ui.uwaga('ładowarki: bez klucza Elocity stan na żywo tylko z EIPA')
    else:
        K.run(['mcopy', '-o', '-i', im, kl, '::WBLAD.KEY'], log=log, env=env, opis='WBLAD.KEY')
        os.remove(kl)
    _kontrola_wblad(im, env, log)


def _wblad_na_karte(img, log, plik):
    off = S.partycja_fat(img)
    env = dict(os.environ, MTOOLS_SKIP_CHECK='1')
    im = '%s@@%d' % (img, off)
    K.run(['mcopy', '-o', '-i', im, plik, '::WBLAD.BIN'], log=log, env=env, opis='WBLAD.BIN (katalog ładowarek)')
    return im, env


def _kontrola_wblad(im, env, log):
    _, out = K.run(['mdir', '-b', '-i', im, '::'], log=log, env=env, opis='kontrola katalogu ładowarek')
    if 'wblad.bin' not in '\n'.join(out or []).lower():
        raise SystemExit('ładowarki: WBLAD.BIN nie trafił na kartę (zobacz log)')


def _ladowarki_kraj(img, log, zlacza, kraj):
    kat, js = _ladowarki_osm(log, kraj)
    plik = os.path.join(K.KARTY, 'tmp', 'WBLAD.BIN')
    os.makedirs(os.path.dirname(plik), exist_ok=True)
    K.py(K.narzedzie('ladowarki.py'), 'zbuduj', '-o', plik, '--katalog', kat, '--osm', js, '--zlacza', ','.join(zlacza),
         log=log, opis='katalog stacji na kartę (OpenStreetMap)', zywo=True)
    im, env = _wblad_na_karte(img, log, plik)
    _kontrola_wblad(im, env, log)


def _wbveup(img, log):
    """\\SystemSD\\wbveup.dll: po odblokowaniu z menu ustawia żądanie aktualizacji (samoblokada po włożeniu)."""
    off = S.partycja_fat(img)
    env = dict(os.environ, MTOOLS_SKIP_CHECK='1')
    K.run(['mcopy', '-o', '-i', '%s@@%d' % (img, off), K.zasob('dll', 'wb_veup.dll'), '::wbveup.dll'], log=log, env=env,
          opis='wbveup.dll (tryb aktualizacji po odblokowaniu)')


def _doom(img, log):
    """\\DOOM\\doom.exe + doom1.wad (shareware 1.9) w katalogu DOOM na karcie."""
    off = S.partycja_fat(img)
    env = dict(os.environ, MTOOLS_SKIP_CHECK='1')
    im = '%s@@%d' % (img, off)
    kod, _ = K.run(['mmd', '-i', im, '::DOOM'], log=log, env=env, check=False, opis='katalog DOOM')
    for f in ('doom.exe', 'doom1.wad'):
        K.run(['mcopy', '-o', '-i', im, K.zasob('doom', f), '::DOOM/' + f], log=log, env=env, opis='DOOM/' + f)
    _, out = K.run(['mdir', '-b', '-i', im, '::DOOM'], log=log, env=env, opis='kontrola katalogu DOOM')
    out = '\n'.join(out or []).lower()
    if 'doom1.wad' not in out or 'doom.exe' not in out:
        raise SystemExit('DOOM: pliki nie trafiły na kartę (zobacz log)')


ALERTY_JSON = os.path.join(K.DANE, 'alerty.json')
AKU12_CFG = os.path.join(K.DANE, 'wb12v.cfg')


def _menu_ladowarek(zd):
    """Cel > Stacja ładowania, menu ZERO EMISSION > Stacje w pobliżu (sprawdzone w emulatorze na .181)"""
    return [zd[k] for k in ('SK_SCT_CHARGING_STATION_CLICK', 'SK_SCT_CHARGE_SPOT_SHOW_CLICK') if zd.get(k)]


def _klawisze(zd):
    """zakres przycisków sprzętowych SK_HWK_* (pierwszy, ostatni): MAPA, MENU, TEL... chowają ekran baterii"""
    a, b = zd.get('SK_HWK_ARRIVE_AREA_CLICK'), zd.get('SK_HWK_VR_SHORT_PRESS')
    return [a, b] if a and b and b - a == 14 else [0, 0]


def _komunikaty(zd):
    """komunikaty klimatyzacji nawigacji (HVAC_CC_ITR_*: pierwszy, ostatni) i ich koniec
    (TIMEOUT_IMP_HVAC_*: pierwszy, ostatni): ekran baterii chowa się na czas komunikatu i wraca"""
    a, b = zd.get('HVAC_CC_ITR_AC_OFF_OPE'), zd.get('HVAC_CC_ITR_STATUS_CHANGE_OPE')
    c, d = zd.get('TIMEOUT_IMP_HVAC_AC_TURN'), zd.get('TIMEOUT_IMP_HVAC_TURN_OFF')
    ok = a and b and c and d and b - a == 8 and d - c == 4
    return [a, b, c, d] if ok else [0, 0, 0, 0]


def _autostart(img, log, Z, alerty, zegar, plan=None):
    """Autostart (leaf_hook --site auto): wba.dll = wb_start.dll, który rejestruje sterownik zegara
    (wbczas.dll) i ładuje alerty (wbalert.dll + wba.cfg). Po przyciskach: trampolina długiego TALK
    (vrlong) musi trafić na fabryczny handler, a autostart zajmuje jego dalszą część."""
    put, co, cfg = [], [], None
    if alerty:
        cfg, opis = _alerty_cfg()
        put += ['WBA.CFG=%s' % cfg, 'WBALERT.DLL=%s' % K.zasob('dll', 'wb_alerty.dll')]
        co.append('alerty (%s)' % opis)
    if zegar:
        put += ['WBCZAS.DLL=%s' % K.zasob('dll', 'wb_czas.dll')]
        co.append('zegar GPS')
    lt = (plan or {}).get('latki') or {}
    if lt.get('ladowarki_menu'):
        # ekran ładowarek od startu w pamięci: przechwytuje Cel > Stacja ładowania; przycisk z tą funkcją
        # (jeśli jest) ładuje drugą kopię, która tylko przełącza ekran pierwszej
        A = Z['adresy']
        zd = A.get('zdarzenia') or {}
        przyc = (plan or {}).get('przyciski') or {}
        inne = [zd[ZG.PRZYCISK_ZDARZENIE[k]] for k, v in przyc.items() if (v or {}).get('akcja') == 'bateria']
        # Cel > Stacja ładowania, menu ZERO EMISSION > Stacje w pobliżu (sprawdzone w emulatorze na .181)
        menu = _menu_ladowarek(zd)
        p = [0, A['EVH_IAT'], zd.get('CAMERA_CC_ITR_VIDEO_SCREEN_ON_REAR') or 0, zd.get('CAMERA_CC_ITR_VIDEO_SCREEN_OFF_REAR') or 0]
        p += (inne + [0, 0, 0])[:3] + (menu + [0, 0, 0])[:3] + [1]
        tmp = os.path.join(K.KARTY, 'tmp'); os.makedirs(tmp, exist_ok=True)
        txt = os.path.join(tmp, 'WBLAD.TXT')
        with open(txt, 'w') as f:
            f.write(','.join('0x%x' % x for x in p) + '\r\n')
        put += ['WBLAD.DLL=%s' % K.zasob('dll', 'wb_ladowarki.dll'), 'WBLAD.TXT=%s' % txt]
        co.append('ładowarki w menu')
        _ladowarki(img, log, lt.get('ladowarki_zlacza') or [], plan)
    if lt.get('logi_menu'):
        # ekran "Wyślij logi do HA" w pamięci od startu: przechwytuje Informacje > (LeafMod) > Pogoda.
        # Ten sam host i klucz co alerty (wba.cfg); bez alertów wba.cfg trafia na kartę tylko dla logów.
        A = Z['adresy']
        zd = A.get('zdarzenia') or {}
        if not zd.get('SK_SCT_WEATHER_CLICK'):
            ui.uwaga('wysyłka logów: brak zdarzenia SK_SCT_WEATHER_CLICK - pomijam')
        else:
            if not cfg:
                cfg, opis = _alerty_cfg()
                put += ['WBA.CFG=%s' % cfg]
            p = [0, A['EVH_IAT'], zd.get('CAMERA_CC_ITR_VIDEO_SCREEN_ON_REAR') or 0, zd.get('CAMERA_CC_ITR_VIDEO_SCREEN_OFF_REAR') or 0,
                 0, 0, 0, zd['SK_SCT_WEATHER_CLICK'], 0, 0, 1]
            tmp = os.path.join(K.KARTY, 'tmp'); os.makedirs(tmp, exist_ok=True)
            txt = os.path.join(tmp, 'WBLOGI.TXT')
            with open(txt, 'w') as f:
                f.write(','.join('0x%x' % x for x in p) + '\r\n')
            put += ['WBLOGI.DLL=%s' % K.zasob('dll', 'wb_logi.dll'), 'WBLOGI.TXT=%s' % txt]
            co.append('wysyłka logów do HA')
    if lt.get('bateria_start'):
        # ekran baterii od startu widoczny; przycisk z tą funkcją (jeśli jest) ładuje drugą kopię,
        # która tylko przełącza ekran pierwszej. Zdarzenie przycisku jest tu po to, żeby go nie liczyć
        # jako "inny klawisz chowa ekran".
        A = Z['adresy']
        zd = A.get('zdarzenia') or {}
        przyc = (plan or {}).get('przyciski') or {}
        wlasny = [zd[ZG.PRZYCISK_ZDARZENIE[k]] for k, v in przyc.items() if (v or {}).get('akcja') == 'bateria']
        inne = [zd[ZG.PRZYCISK_ZDARZENIE[k]] for k, v in przyc.items() if (v or {}).get('akcja') == 'ladowarki']
        if lt.get('ladowarki_menu'):
            inne += _menu_ladowarek(zd)
        p = [(wlasny + [0])[0], A['EVH_IAT'], zd.get('CAMERA_CC_ITR_VIDEO_SCREEN_ON_REAR') or 0, zd.get('CAMERA_CC_ITR_VIDEO_SCREEN_OFF_REAR') or 0]
        p += (inne + [0, 0, 0])[:3] + _klawisze(zd) + [1] + _komunikaty(zd)
        tmp = os.path.join(K.KARTY, 'tmp'); os.makedirs(tmp, exist_ok=True)
        txt = os.path.join(tmp, 'WBBAT.TXT')
        with open(txt, 'w') as f:
            f.write(','.join('0x%x' % x for x in p) + '\r\n')
        put += ['WBBAT.DLL=%s' % K.zasob('dll', 'wb_leafspy.dll'), 'WBBAT.TXT=%s' % txt]
        co.append('ekran baterii po starcie')
        # akumulator 12 V: ostrzeżenia pokazuje wb_alerty (pasek u góry) - bez alertów z HA działa
        # sam, bez wba.cfg (tylko lokalne). Progi: leafmod-dane/wb12v.cfg (opcjonalnie, inaczej domyślne).
        if not alerty:
            put += ['WBALERT.DLL=%s' % K.zasob('dll', 'wb_alerty.dll')]
            co.append('ostrzeżenia 12 V')
        if os.path.exists(AKU12_CFG):
            put += ['WB12V.CFG=%s' % AKU12_CFG]
            co.append('progi 12 V z %s' % os.path.basename(AKU12_CFG))
    args = []
    for p in put:
        args += ['--put', p]
    K.py(K.narzedzie('leaf_hook.py'), img, '--adresy', Z['adresy_json'], '--site', 'auto', '--dlla', K.zasob('dll', 'wb_start.dll'),
         *args, log=log, opis='autostart: wb_start + %s' % ', '.join(co))
    if cfg:
        os.remove(cfg)
    K.py(K.narzedzie('leaf_hook.py'), img, '--adresy', Z['adresy_json'], '--check', '--site', 'auto', log=log, opis='kontrola autostartu')


def _alerty_cfg():
    """wba.cfg z leafmod-dane/alerty.json -> (ścieżka pliku tymczasowego, opis host:port)"""
    try:
        c = json.load(open(ALERTY_JSON))
    except FileNotFoundError:
        raise SystemExit('alerty: brak %s (host, port, klucz - ten sam co w integracji Leafmod w HA: Ustawienia > Urządzenia i usługi > Leafmod > Konfiguruj)' % ALERTY_JSON)
    if not c.get('host') or not re.fullmatch(r'[0-9a-fA-F]{64}', c.get('klucz', '')):
        raise SystemExit('alerty: %s - uzupełnij "host" i "klucz" (64 znaki hex)' % ALERTY_JSON)
    tmp = os.path.join(K.KARTY, 'tmp'); os.makedirs(tmp, exist_ok=True)
    cfg = os.path.join(tmp, 'WBA.CFG')
    with open(cfg, 'w') as f:
        f.write('host=%s\r\nport=%d\r\nsciezka=%s\r\n%sklucz=%s\r\nco_ile=%d\r\nstart=%d\r\ngrzecznosc=%d\r\n' % (
            c['host'], int(c.get('port', 80)), c.get('sciezka', '/api/leafmod/a'), ('logi=%s\r\n' % c['logi']) if c.get('logi') else '', c['klucz'].lower(),
            int(c.get('co_ile', 180)), int(c.get('start', 90)), int(c.get('grzecznosc', 120))))
    os.chmod(cfg, 0o600)
    return cfg, '%s:%s' % (c['host'], c.get('port', 80))


def zbuduj(plan):
    K.katalogi()
    migruj(plan)
    src = _zrodlo(plan)
    ui.naglowek('zgodność karty źródłowej z łatkami')
    Z = ZG.sprawdz(src)
    print(ZG.raport(Z))
    dst = os.path.join(K.KARTY, K.slug(plan['nazwa']) + '.img')
    log = os.path.join(K.KARTY, K.slug(plan['nazwa']) + '.log')
    if os.path.exists(log):
        os.remove(log)
    lt = dict(plan.get('latki', {}))
    for k, _, _ in LATKI:      # łatki, których nie da się (albo nie zatwierdzono) - pomijane z komunikatem
        if lt.get(k) and not ZG.dozwolone(Z, plan, klucz_latki(k)):
            oc, op = ZG.ocena(Z, klucz_latki(k))
            ui.uwaga('%s: pominięta (%s)' % (dict((a, b) for a, b, _ in LATKI)[k],
                     op if oc != 'mozliwe' else 'może działać na %s, ale nie zatwierdzono w planie' % Z['wersja']))
            lt[k] = False
    if not ZG.dozwolone(Z, plan, 'latka:animacja'):
        lt['animacja'] = 'fabryczna'
    info = {'zgoda': True, 'skorka': ZG.ocena(Z, 'latka:skorka')[0] == 'pewne'}
    ui.naglowek('karta "%s" z %s' % (plan['nazwa'], os.path.basename(src)))
    K.kopia_rzadka(src, dst, 'kopia robocza')
    if lt.get('zgoda') and info['zgoda']:
        ui.naglowek('ekran zgody')
        K.py(K.narzedzie('ze0_consent_181.py'), 'patch', dst, '--in-place', log=log, opis='łatka')
        K.py(K.narzedzie('ze0_consent_181.py'), 'verify', dst, log=log, opis='kontrola')
    sk = dict((k, f) for k, _, f in SKORKI).get(lt.get('skorka', 'fabryczna'))
    if sk and info['skorka']:
        ui.naglowek('skórka: %s' % sk)
        skn_put(dst, K.zasob('skorki', sk))
    if lt.get('ikony'):
        ui.naglowek('ikony sieci')
        _ikony(dst, log)
    if sk and info['skorka']:
        # polski interfejs siedzi w slocie włoskim: rodzaje POI (z danych mapy, nie ze skórki) też po polsku
        ui.naglowek('polskie nazwy rodzajów POI')
        tx = ['--tsv', K.zasob('teksty', 'poi-pl-it.tsv'), '--slot', 'it']
        kod, _ = K.py(K.narzedzie('skn_teksty.py'), dst, '--osm2leaf', _ol(), *tx, log=log, check=False,
                      opis='menu: "Miejsca ciekawe" -> "POI"')
        if kod:
            ui.uwaga('pozycja menu zostaje "Miejsca ciekawe" (zobacz log)')
        else:
            K.py(K.narzedzie('skn_teksty.py'), dst, '--osm2leaf', _ol(), '--check', tx[1], '--slot', 'it', log=log,
                 opis='kontrola tekstu menu')
        kod, _ = K.py(K.narzedzie('poi_nazwy.py'), dst, '--osm2clarion', K.ustawienia()['osm2clarion'], log=log,
                      check=False, opis='rodzaje i kuchnie POI (ICADM001)')
        if kod:
            ui.uwaga('rodzaje POI zostają po włosku (zobacz log)')
        else:
            K.py(K.narzedzie('poi_nazwy.py'), dst, '--osm2clarion', K.ustawienia()['osm2clarion'], '--check', log=log,
                 opis='kontrola rodzajów POI')
    if lt.get('stacje'):
        ui.naglowek('stacje paliw zawsze widoczne')
        kod, _ = K.py(_olt('landmark_kinds.py'), 'patch', dst, '--in-place', log=log, check=False, opis='łatka Navi.exe')
        if kod:
            ui.uwaga('stacje paliw: sygnatura nie pasuje do tej wersji Navi.exe - pominięte')
    if lt.get('radary_canard'):
        ui.naglowek('fotoradary tylko z CANARD')
        _radary(dst, log)
    if lt.get('poi'):
        ui.naglowek('wyszukiwarka POI: %d kategorii' % len(lt.get('poi_kategorie') or []))
        _poi(dst, log, plan, lt)
    if lt.get('poi_nazwy'):
        ui.naglowek('polskie nazwy kategorii POI')
        _poi_nazwy(dst, log)
    if lt.get('znacznik'):
        ui.naglowek('znacznik auta: Leaf (%s)' % lt.get('znacznik_kolor', 'czarny'))
        _znacznik(dst, log, lt.get('znacznik_kolor', 'czarny'))
    if lt.get('odblokowanie'):
        if True:
            ui.naglowek('odblokowanie karty z menu')
            veup = []
            if lt.get('samoblokada'):           # po odblokowaniu: tryb aktualizacji, karta po włożeniu sama się blokuje
                kod, _ = K.py(K.narzedzie('card_unlock.py'), dst, '--adresy', Z['adresy_json'], '--veup', log=log, check=False,
                              opis='łatka Navi.exe (DSK8->DSK1, bez formatu, potem tryb aktualizacji)')
                if kod:
                    ui.uwaga('odblokowanie z trybem aktualizacji tylko na X210ECNI.181 - zwykłe odblokowanie')
                else:
                    veup = ['--veup']
                    _wbveup(dst, log)
            if not veup:
                kod, _ = K.py(K.narzedzie('card_unlock.py'), dst, '--adresy', Z['adresy_json'], log=log, check=False, opis='łatka Navi.exe (DSK8->DSK1, bez formatu)')
            if kod:
                ui.uwaga('odblokowanie z menu: bajty nie pasują do tej wersji Navi.exe - pominięte')
            else:
                K.py(K.narzedzie('card_unlock.py'), dst, '--adresy', Z['adresy_json'], '--check', *veup, log=log, opis='kontrola odblokowania')
                # teksty pozycji menu i okienek: angielski zawsze, polski (slot włoski) przy polskiej skórce
                pref = 'odblokowanie-veup' if veup else 'odblokowanie'
                tx = ['--tsv', K.zasob('teksty', pref + '-en.tsv'), '--slot', 'en']
                if sk and info['skorka']:
                    tx += ['--tsv', K.zasob('teksty', pref + '-pl-it.tsv'), '--slot', 'it']
                kod, _ = K.py(K.narzedzie('skn_teksty.py'), dst, '--osm2leaf', _ol(), *tx, log=log, check=False,
                              opis='teksty menu: "Odblokuj kartę SD z mapami"')
                if kod:
                    ui.uwaga('odblokowanie z menu działa, ale tekst pozycji zostaje fabryczny (zobacz log)')
                else:
                    K.py(K.narzedzie('skn_teksty.py'), dst, '--osm2leaf', _ol(),
                         *[('--check' if x == '--tsv' else x) for x in tx], log=log, opis='kontrola tekstów')
    if lt.get('logi_menu') and info['skorka']:
        # Informacje > Informacje o ruchu > Pogoda -> Informacje > LeafMod > Wyślij logi do HA (TMC w Polsce nie działa)
        ui.naglowek('menu: Informacje > LeafMod')
        tx = ['--tsv', K.zasob('teksty', 'logi-en.tsv'), '--slot', 'en']
        if sk:
            tx += ['--tsv', K.zasob('teksty', 'logi-pl-it.tsv'), '--slot', 'it']
        kod, _ = K.py(K.narzedzie('skn_teksty.py'), dst, '--osm2leaf', _ol(), *tx, log=log, check=False,
                      opis='teksty menu: LeafMod, "Wyślij logi do HA"')
        if kod:
            ui.uwaga('wysyłka logów działa, ale menu zostaje "Informacje o ruchu > Pogoda" (zobacz log)')
    if lt.get('lektor'):
        ui.naglowek('polski lektor (%s)' % lt.get('lektor_paczka', PACZKA_PIPER))
        _lektor(dst, log, lt.get('lektor_en'), lt.get('lektor_paczka', PACZKA_PIPER))
    an = dict((k, f) for k, _, f in ANIMACJE).get(lt.get('animacja', 'fabryczna'))
    if lt.get('animacja') == 'rysunek':
        from . import animacja as A
        r = lt.get('rysunek') or {}
        if not os.path.isfile(r.get('plik', '')):
            raise SystemExit('brak rysunku do animacji (%s) - wybierz go ponownie w łatkach' % r.get('plik'))
        ui.naglowek('animacja startowa z rysunku %s' % os.path.basename(r.get('zrodlo', r['plik'])))
        wzor = os.path.join(K.DANE, 'animacja_oryginalna.001')
        if not os.path.exists(wzor):
            K.py(_olt('opng.py'), 'card', dst, '--save', wzor, log=log, opis='kopia oryginalnej animacji')
        plik = os.path.join(K.KARTY, 'tmp', 'animacja_rysunek.001')
        os.makedirs(os.path.dirname(plik), exist_ok=True)
        A.zbuduj(r['plik'], wzor, plik, _olt('opng.py'), log=log, detal=r.get('detal', '0.6'),
                 napis=r.get('napis', 'LEAF'), podpis=r.get('podpis', 'ZERO EMISSION'))
        _animacja(dst, plik, log)
    elif an:
        ui.naglowek('animacja startowa: %s' % an)
        _animacja(dst, K.zasob('animacje', an), log)
    if plan.get('przyciski'):
        ui.naglowek('przyciski')
        _przyciski(dst, plan, log, Z)
    if lt.get('alerty') or lt.get('zegar') or lt.get('ladowarki_menu') or lt.get('bateria_start') or lt.get('logi_menu'):
        ui.naglowek('start z karty: %s' % ', '.join(x for x, w in (('alerty z Home Assistanta', lt.get('alerty')),
                                                                     ('zegar z GPS', lt.get('zegar')),
                                                                     ('ładowarki w menu', lt.get('ladowarki_menu')),
                                                                     ('ekran baterii po starcie', lt.get('bateria_start')),
                                                                     ('wysyłka logów do HA', lt.get('logi_menu'))) if w))
        _autostart(dst, log, Z, lt.get('alerty'), lt.get('zegar'), dict(plan, latki=lt))
    if lt.get('samoblokada'):
        # ostatni krok: zmienia tylko dwa banki obrazu B (tryb aktualizacji), obraz A i mapa bez zmian
        ui.naglowek('samoblokada karty (obraz B)')
        K.py(K.narzedzie('card_selflock.py'), 'apply', dst, '--exe', K.zasob('exe', 'wblock.exe'), log=log,
             opis='wblock.exe w miejscu PRGUpdate.exe (oba banki)')
        K.py(K.narzedzie('card_selflock.py'), 'status', dst, log=log, opis='kontrola banków B')
    if os.path.getsize(dst) != os.path.getsize(src) or not S.mbr_ok(dst):
        raise SystemExit('obraz ma złą wielkość albo uszkodzony MBR')
    if K.GADATLIWY:
        print(S.opis_karty(dst))
    kw = K.ustawienia().get('kopia_windows')
    if kw:
        if os.path.isdir(kw) and K.wolne_gb(kw) > 8.5:
            ui.naglowek('kopia dla Windows: %s' % kw)
            K.kopia_rzadka(dst, os.path.join(kw, os.path.basename(dst)), 'kopia dla Windows')
        else:
            ui.uwaga('nie kopiuję do %s (brak katalogu albo < 8,5 GB wolnego)' % kw)
    plan['zbudowano'] = {'data': K.teraz(), 'obraz': dst, 'zrodlo': src}
    K.zapisz_json(plan_plik(plan['nazwa']), plan)
    ui.naglowek('GOTOWE: %s  (log: %s)' % (dst, log))
    return dst


def menu():
    plany = wszystkie_plany()
    poz = [('nowa', 'Nowa karta')] + [(p['nazwa'], 'Popraw / zbuduj ponownie: %s' % p['nazwa']) for p in plany]
    try:
        w = ui.menu('Karta: wybierz albo utwórz konfigurację', poz)
        if w == 'nowa':
            nazwa = ui.tekst('Nazwa karty (np. "karta5", "dla Agaty"):', 'karta')
            plan = {'nazwa': nazwa, 'utworzono': K.teraz()}
        else:
            plan = next(p for p in plany if p['nazwa'] == w)
            migruj(plan)
        zs = [z for z in mapy.wszystkie() if os.path.exists(mapy.obraz(z))]
        if not zs:
            ui.info('Nie ma jeszcze zbudowanych zestawów map. Karta będzie miała mapę z oryginalnej karty.\n'
                    '(Zestaw map zbudujesz w menu "Mapy".)')
            plan['zestaw'] = None
        else:
            poz = [(z['slug'], '%s (zbudowany %s)' % (z['nazwa'], z['zbudowano']['data'] if z.get('zbudowano') else '?'))
                   for z in zs] + [('brak', 'Mapa z oryginalnej karty (bez przebudowy)')]
            s = ui.wybor_jednego('Zestaw map:', poz, plan.get('zestaw') or zs[0]['slug'])
            plan['zestaw'] = None if s == 'brak' else s
        ui.naglowek('sprawdzam kartę źródłową')
        Z = ZG.sprawdz(_zrodlo(plan))
        ui.info('Co da się zrobić na tej karcie:\n\n' + ZG.raport(Z))
        menu_przyciski(plan, Z)
        menu_latki(plan, Z)
        K.zapisz_json(plan_plik(plan['nazwa']), plan)
        if not ui.tak_nie(podsumowanie(plan) + '\n\nZbudować obraz?'):
            return
    except ui.Anulowano:
        return
    img = zbuduj(plan)
    from . import nagraj
    if ui.tak_nie('Obraz gotowy:\n%s\n\nNagrać go teraz na kartę SD?' % img, False):
        nagraj.nagraj(img)
