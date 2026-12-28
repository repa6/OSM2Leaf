"""Zgodność karty źródłowej z łatkami leafmod.

Dla każdej łatki i każdego przycisku ocena:
  pewne      - wersja X210ECNI.181 (na niej robiono i sprawdzano w aucie) i wszystko się zgadza
  mozliwe    - inna wersja, ale miejsca łatki znalezione jednoznacznie (narzedzia/adresy.py) albo
               narzędzie łatki rozpoznaje tę wersję; nałoży się, w aucie niesprawdzone
  niemozliwe - nie da się nałożyć: kreator ją pomija
  juz        - na karcie źródłowej ta zmiana już jest
"""
import json
import os
import subprocess
import sys

from . import konf as K
from . import ui

WZORZEC = 'X210ECNI.181'
ZNAK = {'pewne': '✓', 'mozliwe': '?', 'niemozliwe': '✗', 'juz': '='}
SLOWO = {'pewne': 'działa', 'mozliwe': 'MOŻE działać', 'niemozliwe': 'NIE DA SIĘ', 'juz': 'już jest'}

PRZYCISK_ZDARZENIE = {'vr': 'SK_HWK_VR_SHORT_PRESS', 'vrlong': 'SK_HWK_VR_LONG_PRESS',
                      'range': 'SK_HWK_ARRIVE_AREA_CLICK', 'ev': 'SK_HWK_EV_CLICK'}
NAZWY = {
    'btn:vr': 'przycisk TALK krótko', 'btn:vrlong': 'przycisk TALK przytrzymany',
    'btn:range': 'niebieski przycisk', 'btn:ev': 'przycisk ZERO EMISSION',
    'akcja:bateria': 'ekran baterii + rejestrator CAN', 'akcja:ladowarki': 'ładowarki w pobliżu', 'akcja:kanal': 'kanał CARWINGS',
    'akcja:asystent': 'asystent głosowy telefonu', 'akcja:serwis': 'menu serwisowe',
    'akcja:modem': 'sonda modemu', 'akcja:sonda': 'sonda BT/USB', 'akcja:obd': 'sonda adaptera OBD', 'akcja:doom': 'DOOM',
    'latka:zgoda': 'bez ekranu zgody', 'latka:stacje': 'stacje paliw zawsze widoczne',
    'latka:odblokowanie': 'odblokowanie karty z menu', 'latka:samoblokada': 'samoblokada karty',
    'latka:alerty': 'alerty z Home Assistanta', 'latka:zegar': 'zegar z GPS bez błędu 2007', 'latka:ladowarki_menu': 'ładowarki zamiast fabrycznego wyszukiwania', 'latka:bateria_start': 'stan baterii jako ekran domyślny', 'latka:logi_menu': 'wysyłka logów do HA z menu Informacje', 'latka:skorka': 'skórki i polskie menu',
    'latka:lektor': 'polski lektor', 'latka:ikony': 'ikony sieci na mapie', 'latka:radary_canard': 'fotoradary tylko z CANARD', 'latka:poi': 'wyszukiwarka POI z wybranych kategorii', 'latka:poi_nazwy': 'polskie nazwy kategorii POI',
    'latka:znacznik': 'znacznik auta Leaf', 'latka:animacja': 'animacja startowa',
}


def _run(args):
    r = subprocess.run([sys.executable] + args, capture_output=True, text=True)
    return r.returncode, (r.stdout + r.stderr).strip()


def _niesprawdzone(Z, opis):
    return ('pewne', opis) if Z['wersja'] == WZORZEC else ('mozliwe', opis + ' - na %s niesprawdzone' % Z['wersja'])


def sprawdz(img):
    """-> dict(wersja, czesc, adresy (dict), adresy_json (ścieżka), oceny {klucz: (ocena, opis)})."""
    from . import srodowisko as S
    ol = K.ustawienia()['osm2leaf']
    tmp = os.path.join(K.KARTY, 'tmp')
    os.makedirs(tmp, exist_ok=True)
    aj = os.path.join(tmp, 'adresy-%s.json' % os.path.basename(img))
    kod, out = _run([K.narzedzie('adresy.py'), img, '--osm2leaf', ol, '--json', aj])
    if kod or not os.path.exists(aj):
        raise SystemExit('sprawdzenie zgodności karty nie powiodło się:\n%s' % out[-800:])
    A = json.load(open(aj))
    F = A['funkcje']
    Z = dict(wersja=A['wersja'], czesc=A['czesc'], adresy=A, adresy_json=aj, oceny={})
    O = Z['oceny']
    zd = F.get('zdarzenia', ('niemozliwe', '?'))

    # przyciski
    for b in ('vr', 'ev', 'range', 'vrlong'):
        oc = F.get(b, ('niemozliwe', 'brak oceny'))
        if b != 'vrlong' and F['przyciski'][0] == 'niemozliwe':
            oc = F['przyciski']
        if oc[0] != 'niemozliwe' and not (A.get('zdarzenia') or {}).get(PRZYCISK_ZDARZENIE[b]):
            oc = ('mozliwe' if oc[0] == 'pewne' else oc[0], oc[1] + '; numer zdarzenia przycisku nieznany')
        O['btn:' + b] = tuple(oc)

    # akcje pod przyciskami
    O['akcja:bateria'] = tuple(zd) if A.get('EVH_IAT') else ('niemozliwe', 'nie znaleziono importu EventHandler')
    O['akcja:ladowarki'] = O['akcja:bateria']     # ten sam przycisk i ekran; pozycja z OBJDLL (OBJ_GpsInfo_read)
    if zd[0] != 'niemozliwe' and not (A.get('stany') or {}).get('CWS_INFO_FAVORITE_CHANNEL_LIST_INI'):
        O['akcja:kanal'] = ('niemozliwe', 'brak stanu CWS_INFO_FAVORITE_CHANNEL_LIST_INI')
    else:
        O['akcja:kanal'] = tuple(zd)
    O['akcja:serwis'] = tuple(zd)
    O['akcja:asystent'] = tuple(F.get('asystent', ('niemozliwe', '?')))
    for a in ('modem', 'sonda', 'doom', 'obd'):
        O['akcja:' + a] = _niesprawdzone(Z, 'ogólne funkcje systemu')

    # łatki
    kod, out = _run([K.narzedzie('ze0_consent_181.py'), 'patch', img, '--dry-run'])
    if kod == 0:
        O['latka:zgoda'] = ('pewne', 'narzędzie zna tę wersję (%s)' % Z['wersja'])
    elif _run([K.narzedzie('ze0_consent_181.py'), 'verify', img])[0] == 0:
        O['latka:zgoda'] = ('juz', 'ekran zgody już usunięty')
    else:
        O['latka:zgoda'] = ('niemozliwe', out.splitlines()[-1][:160] if out else 'nieznana wersja')
    kod, out = _run([os.path.join(ol, 'tools', 'landmark_kinds.py'), 'show', img])
    if kod == 0 and 'factory' in out:
        O['latka:stacje'] = _niesprawdzone(Z, 'blok ustawień znaleziony')
    elif kod == 0 and 'patched' in out:
        O['latka:stacje'] = ('juz', 'już włączone')
    else:
        O['latka:stacje'] = ('niemozliwe', (out.splitlines() or ['blok ustawień nie znaleziony'])[-1][:160])
    O['latka:odblokowanie'] = tuple(F.get('odblokowanie', ('niemozliwe', '?')))
    kod, out = _run([K.narzedzie('card_selflock.py'), 'status', img])
    if kod == 0 and out.count('sums ok') >= 2 and 'MapCardLock' not in out:
        O['latka:samoblokada'] = _niesprawdzone(Z, 'PRGUpdate.exe w obu bankach obrazu B')
    elif 'MapCardLock' in out:
        O['latka:samoblokada'] = ('juz', 'obraz B ma już MapCardLock')
    else:
        O['latka:samoblokada'] = ('niemozliwe', (out.splitlines() or ['obraz B nieczytelny'])[-1][:160])
    O['latka:alerty'] = tuple(F.get('auto', ('niemozliwe', '?')))
    au = tuple(F.get('auto', ('niemozliwe', '?')))
    O['latka:zegar'] = au if au[0] == 'niemozliwe' else \
        ('mozliwe', 'sterownik GPS jest w pamięci radia, nie na karcie: wbczas.dll sprawdza go przy starcie i bez zgodności nic nie zmienia')
    if au[0] == 'niemozliwe':
        O['latka:ladowarki_menu'] = au
    elif not A.get('EVH_IAT') or not (A.get('zdarzenia') or {}).get('SK_SCT_CHARGING_STATION_CLICK'):
        O['latka:ladowarki_menu'] = ('niemozliwe', 'brak importu EventHandler albo zdarzenia SK_SCT_CHARGING_STATION_CLICK')
    else:
        O['latka:ladowarki_menu'] = tuple(zd)
    if au[0] == 'niemozliwe':
        O['latka:logi_menu'] = au
    elif not A.get('EVH_IAT') or not (A.get('zdarzenia') or {}).get('SK_SCT_WEATHER_CLICK'):
        O['latka:logi_menu'] = ('niemozliwe', 'brak importu EventHandler albo zdarzenia SK_SCT_WEATHER_CLICK')
    else:
        O['latka:logi_menu'] = tuple(zd)
    # ekran baterii po starcie: autostart + to samo co ekran baterii z przycisku
    O['latka:bateria_start'] = au if au[0] == 'niemozliwe' else tuple(O.get('akcja:bateria', ('niemozliwe', '?')))
    try:
        sk = S.skorka_sha(img) == S.SKORKA_181
    except Exception:
        sk = False
    O['latka:skorka'] = ('pewne', 'fabryczna skórka .181') if sk else \
        ('niemozliwe', 'skórki leafmod są zrobione z fabrycznej skórki .181, a ta karta ma inną')
    O['latka:lektor'] = _niesprawdzone(Z, 'pliki dźwiękowe na karcie')
    O['latka:ikony'] = _niesprawdzone(Z, 'plik ikon w danych mapy')
    O['latka:radary_canard'] = _niesprawdzone(Z, 'radary w kafelkach mapy')
    O['latka:poi'] = _niesprawdzone(Z, 'plik POINT kraju w REFER001')
    O['latka:poi_nazwy'] = _niesprawdzone(Z, 'słownik kategorii POI w REFER001/ICADM001')
    O['latka:znacznik'] = _niesprawdzone(Z, 'obrazek w obrazie A')
    O['latka:animacja'] = _niesprawdzone(Z, 'animacja na wzór animacji z tej karty')
    return Z


def raport(Z):
    out = ['Karta źródłowa: %s (%s)' % (Z['wersja'], Z['czesc'])]
    if Z['wersja'] != WZORZEC:
        out.append('leafmod powstał na X210ECNI.181. Na innej wersji łatki szukają swoich miejsc same;')
        out.append('„MOŻE działać” = miejsce znalezione jednoznacznie, ale nikt tego nie sprawdził w aucie.')
    out.append('')
    for k in NAZWY:
        if k in Z['oceny']:
            oc, op = Z['oceny'][k]
            out.append('%s %-34s %-12s %s' % (ZNAK[oc], NAZWY[k], SLOWO[oc], op))
    return '\n'.join(out)


def ocena(Z, klucz):
    return Z['oceny'].get(klucz, ('niemozliwe', 'brak oceny'))


def dozwolone(Z, plan, klucz):
    """Czy wolno to zrobić przy budowie: pewne, albo możliwe i zatwierdzone w planie dla tej wersji."""
    oc = ocena(Z, klucz)[0]
    if oc == 'pewne':
        return True
    return oc == 'mozliwe' and (plan.get('zgody') or {}).get(klucz) == Z['wersja']


def zatwierdz(Z, plan, klucze):
    """Pyta o zgodę na łatki 'mozliwe'; zwraca listę zatwierdzonych."""
    klucze = [k for k in klucze if ocena(Z, k)[0] == 'mozliwe'
              and (plan.get('zgody') or {}).get(k) != Z['wersja']]
    if not klucze:
        return []
    txt = ('Te elementy MOGĄ działać na tej karcie (%s), ale nie są sprawdzone:\n\n' % Z['wersja'] +
           '\n'.join('  ? %s - %s' % (NAZWY.get(k, k), ocena(Z, k)[1]) for k in klucze) +
           '\n\nMiejsca łatek znalazły się jednoznacznie, więc łatki się nałożą. Czy radio zadziała\n'
           'po nich tak samo jak na .181 - tego nie wiadomo. Oryginalna karta zostaje nietknięta.\n' +
           ('\nSamoblokada działa w trybie aktualizacji. Gdyby na tej wersji nie zadziałała, włóż\n'
            'oryginalną kartę: fabryczny program aktualizacji pozwala anulować aktualizację.\n'
            if 'latka:samoblokada' in klucze else '') +
           '\nUżyć ich?')
    if ui.tak_nie(txt, False):
        z = plan.setdefault('zgody', {})
        for k in klucze:
            z[k] = Z['wersja']
        return klucze
    return []
