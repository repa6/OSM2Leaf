"""Testy trybu Leaf ZE1 na sztucznych kartach (nie zawierają danych Nissana ani Clariona).

    OSM2CLARION=~/leaf-ze1/osm2clarion python3 -m unittest discover -s leafmod/testy

Potrzebny klon https://github.com/albertbm/osm2clarion (cardinfo, gen_profile, tests/fakecard.py) i uv.
"""
import json
import os
import subprocess
import sys
import tempfile
import tomllib
import unittest

LM = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.expanduser(os.environ.get('OSM2CLARION', '~/leaf-ze1/osm2clarion'))
MA_REPO = os.path.exists(os.path.join(REPO, 'tests', 'fakecard.py'))
_TMP = tempfile.TemporaryDirectory()
os.environ.update(LEAFMOD_AUTO='ZE1', LEAFMOD_HOME=_TMP.name, LEAFMOD_UI='tekst')
sys.path[:0] = [LM, os.path.join(REPO, 'tests')]
from lm import konf as K                                    # noqa: E402
from lm import mapy, srodowisko as S                        # noqa: E402

PL4 = ('B48R050R', 'B48R058R', 'B50R050R', 'B50R058R')


def srodowisko(**kw):
    return dict({k: v for k, v in os.environ.items() if not k.startswith('LEAFMOD_')}, **kw)


class Polecenia(unittest.TestCase):
    def test_ze1_odmawia_latek_ze0(self):
        for c in ('karta', 'zbuduj', 'log', 'przejazdy'):
            r = subprocess.run([sys.executable, os.path.join(LM, 'leafmod.py'), '--ze1', c, 'x'], capture_output=True,
                               text=True, env=srodowisko(LEAFMOD_HOME=_TMP.name))
            self.assertNotEqual(r.returncode, 0, c)
            self.assertIn('ZE0', r.stderr)

    def test_katalogi_dwoch_aut_sa_osobne(self):
        kod = 'from lm import konf as K; print(K.LEAF, K.AUTO)'
        for auto, kat in (('ZE0', 'leaf'), ('ZE1', 'leaf-ze1')):
            o = subprocess.run([sys.executable, '-c', kod], cwd=LM, env=srodowisko(HOME='/h', LEAFMOD_AUTO=auto),
                               capture_output=True, text=True).stdout
            self.assertEqual(o.split(), ['/h/' + kat, auto])


@unittest.skipUnless(MA_REPO, 'brak klonu osm2clarion (zmienna OSM2CLARION)')
class Karta(unittest.TestCase):
    def setUp(self):
        import fakecard
        self.fc = fakecard
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.d = t.name
        K.ustawienia().update(osm2clarion=REPO, kopia_windows='')
        K.katalogi()
        p = os.path.join(K.DANE, 'kafelki.txt')
        if os.path.exists(p):
            os.remove(p)

    def karta(self, drzewo=None, nazwa='k.img', **kw):
        p = os.path.join(self.d, nazwa)
        self.fc.make(p, drzewo or self.fc.qy8(tiles=kw.pop('tiles', PL4), **kw))
        return p

    def zamien(self, modul, nazwa, na):
        self.addCleanup(setattr, modul, nazwa, getattr(modul, nazwa))
        setattr(modul, nazwa, na)

    def zestaw(self):
        K.ustawienia()['baza'] = self.karta()
        g = {'kraj': {'id': 49715, 'iso_num': 616, 'bbox': mapy.POLSKA['bbox'], 'ringi': []}, 'regiony': [], 'poziom': 4}
        self.zamien(mapy, 'granice', lambda kraj=None: g)
        return dict(next(z for z in mapy.PRESETY if z['slug'] == 'polska'))

    def test_karta_ze1_przyjeta(self):
        i = S.karta_ze1(self.karta())
        self.assertEqual((i.generation, i.data_version), (218, '17/09/01/01'))
        self.assertIn('Leaf ZE1', S.opis_karty(i.path))

    def test_inne_karty_odrzucone(self):
        for opis, p in (('QY7', self.karta(self.fc.qy7(), 'a.img')),
                        ('AZE0', self.karta(nazwa='b.img', skin='SK14ELNI.062', version='14/11/17/01')),
                        ('USA', self.karta(nazwa='c.img', skin='SK18NBNI.120', db='GNAMX-30-105-100')),
                        ('bez kafelków', self.karta(self.fc.qy8(tiles=()), 'd.img'))):
            with self.subTest(opis), self.assertRaises(SystemExit):
                S.karta_ze1(p)

    def test_kafelki_z_karty(self):
        K.ustawienia()['baza'] = self.karta()
        self.assertEqual(mapy.kafelki_karty(), sorted(PL4))

    def test_profil_polski_jest_dla_qy8(self):
        with open(mapy._profil(self.zestaw()), 'rb') as f:
            d = tomllib.load(f)
        self.assertEqual((d['format'], d['country']), ('x08-03', 616))
        self.assertEqual(d['units'], {'ZE1': {'version': '17/09/01/01'}})
        self.assertEqual(d['areas']['polska']['cells'], list(PL4))
        self.assertFalse(d['build']['point'])

    def test_osm2clarion_przyjmuje_profil_i_karte(self):
        prof = mapy._profil(self.zestaw())
        self.assertIn('card', mapy._kroki(prof, REPO))
        kod = ('import sys; sys.path[:0]=["tools","."]; import build, doctor, clarion_profile\n'
               'P=clarion_profile.load(sys.argv[1])\n'
               'r=doctor.check_base(sys.argv[2], P.fmt.name, P.raw["units"])\n'
               'print(doctor.render(r)); sys.exit(any(x.level==doctor.FAIL for x in r))')
        r = subprocess.run(['uv', 'run', 'python', '-c', kod, prof, K.ustawienia()['baza']], cwd=REPO,
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn('for unit ZE1', r.stdout)

    def test_brak_kafelka_zatrzymuje_budowe(self):
        z = self.zestaw()
        K.ustawienia()['baza'] = self.karta(nazwa='e.img', tiles=PL4[:2])
        self.zamien(mapy.ui, 'tak_nie', lambda *a, **k: False)
        with self.assertRaisesRegex(SystemExit, 'B50R050R'):
            mapy.zbuduj(z)

    def budowa(self, kod, tail):
        z = self.zestaw()
        wywolania = []

        def run(cmd, **kw):
            wywolania.append(cmd)
            with open(cmd[cmd.index('--out') + 1] + ('.partial' if kod else ''), 'wb') as f:
                f.write(b'x')
            return kod, tail
        self.zamien(mapy.K, 'run', run)
        self.zamien(mapy.ui, 'tak_nie', lambda *a, **k: False)
        self.zamien(mapy, 'pobierz_osm', lambda **k: K.ustawienia()['baza'])
        self.zamien(mapy.K, 'wolne_gb', lambda p: 100)
        return mapy.zbuduj(z), wywolania

    def test_budowa(self):
        out, w = self.budowa(0, [])
        self.assertTrue(os.path.exists(out))
        self.assertEqual(w[0][w[0].index('--base') + 1], K.ustawienia()['baza'])
        with open(mapy.plik('polska')) as f:
            self.assertEqual(json.load(f)['zbudowano']['obraz'], out)

    def test_nieudana_kontrola_nie_daje_karty(self):
        with self.assertRaisesRegex(SystemExit, 'nie nagrywaj'):
            self.budowa(1, ['===== check'])


if __name__ == '__main__':
    unittest.main()
