#!/usr/bin/env python3
"""glos_odsluch.py - komunikaty polskiego lektora do odsłuchu na komputerze.

Nawigacja nie czyta tekstu: każdy komunikat (7500 numerów, 1119 niepustych) to lista klipów
i pauz z archiwum SPEECH/<ll>/GID/S<ll>00000.GID. To narzędzie składa archiwum tak jak kreator
(OSM2Leaf gid_voice.py build: przycięcie ciszy, głośność jak w oryginale, limiter, ADPCM),
wycina z niego klipy po tej obróbce, czyli tak, jak zagra je radio, i pisze stronę index.html,
która odtwarza każdy komunikat klip po klipie z pauzami z tabeli - po polsku i po angielsku.

Praca nad głosem: popraw kolumnę 3 w TSV (domyślnie OSM2Leaf skins/polish-ui/voice-pl.tsv),
uruchom ponownie z --synteza: zsyntezuje tylko klipy, których tekst się zmienił, i odświeży
stronę. Pliki z klipami są do odsłuchu u siebie (fabryczne nagrania Nissana), nie do publikacji.

  glos_odsluch.py [--praca ~/leaf/work-pl-ui] [--osm2leaf ~/leaf/OSM2Leaf] [--tsv TSV]
                  [--synteza] [-o KATALOG]

--praca: katalog roboczy lektora z kreatora (SBE00000.GID z karty, wavs/, venv/, model Piper).
"""
import argparse
import hashlib
import html
import json
import shutil
import os
import subprocess
import sys
import tempfile
import wave

LEAF = os.path.expanduser('~/leaf')


def tekst_klucz(t):
    return hashlib.sha1(t.encode('utf-8')).hexdigest()[:12]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--praca', default=os.path.join(LEAF, 'work-pl-ui'))
    ap.add_argument('--osm2leaf', default=os.path.join(LEAF, 'OSM2Leaf'))
    ap.add_argument('--tsv')
    ap.add_argument('--gid', help='fabryczne SBE00000.GID (domyślnie z --praca)')
    ap.add_argument('--synteza', action='store_true', help='zsyntezuj klipy, których tekst się zmienił (Piper z --praca)')
    ap.add_argument('--tempo', default='0.95', help='length-scale Pipera, jak w kreatorze')
    ap.add_argument('-o', '--wynik', help='domyślnie Downloads/navi leaf/glos (dla paczki: glos/<nazwa>)')
    ap.add_argument('--wav-dir', help='paczka lektora (lektor.py): jej nagrania nad nagraniami Pipera z --praca')
    ap.add_argument('--tsv-paczki', help='teksty paczki (teksty.tsv) do podpisów na stronie')
    a = ap.parse_args()
    baza = '/mnt/c/Users/wbiel/Downloads/navi leaf/glos'
    a.wynik = a.wynik or (os.path.join(baza, os.path.basename(os.path.normpath(a.wav_dir))) if a.wav_dir else baza)
    sys.path.insert(0, os.path.join(a.osm2leaf, 'tools'))
    import gid_voice as G
    tsv = a.tsv or os.path.join(a.osm2leaf, 'skins', 'polish-ui', 'voice-pl.tsv')
    gid = a.gid or os.path.join(a.praca, 'SBE00000.GID')
    if not a.gid and not os.path.exists(gid) and os.path.exists('/mnt/f/SPEECH/BE/GID/SBE00000.GID'):
        gid = '/mnt/f/SPEECH/BE/GID/SBE00000.GID'        # karta w czytniku pod F:
    wavs = os.path.join(a.praca, 'wavs')
    if not os.path.exists(gid):
        sys.exit('brak %s - zbuduj raz kartę z polskim lektorem albo podaj --gid' % gid)
    rows = G.load_tsv(tsv)
    os.makedirs(wavs, exist_ok=True)

    # które klipy trzeba zsyntezować: brak pliku albo inny tekst niż przy ostatniej syntezie
    pam_p = os.path.join(wavs, 'teksty.json')
    try:
        pam = json.load(open(pam_p, encoding='utf-8'))
    except (OSError, ValueError):     # pierwszy raz: istniejące pliki są z bieżącego TSV
        pam = {str(k): tekst_klucz(pl) for k, (_, pl) in rows.items()
               if pl and os.path.exists(os.path.join(wavs, '%03d.wav' % k))}
    zmiana = [k for k, (_, pl) in sorted(rows.items())
              if pl and (pam.get(str(k)) != tekst_klucz(pl) or not os.path.exists(os.path.join(wavs, '%03d.wav' % k)))]
    if zmiana and not a.synteza:
        print('UWAGA: %d klipów ma nowy tekst albo brak nagrania (%s...) - uruchom z --synteza'
              % (len(zmiana), ', '.join(map(str, zmiana[:8]))))
    if zmiana and a.synteza:
        venv_py = os.path.join(a.praca, 'venv', 'bin', 'python')
        model = os.path.join(a.praca, 'pl_PL-gosia-medium.onnx')
        if not (os.path.exists(venv_py) and os.path.exists(model)):
            sys.exit('brak Pipera albo modelu w %s - zbuduj raz kartę z polskim lektorem' % a.praca)
        with tempfile.NamedTemporaryFile('w', suffix='.tsv', delete=False, encoding='utf-8') as t:
            for k in zmiana:
                t.write('%d\t%s\t%s\n' % (k, rows[k][0], rows[k][1]))
        print('synteza %d klipów...' % len(zmiana))
        subprocess.run([venv_py, os.path.join(a.osm2leaf, 'tools', 'gid_voice.py'), 'synth', '--tsv', t.name,
                        '--model', model, '-o', wavs, '--length-scale', a.tempo,
                        '--piper', os.path.join(a.praca, 'venv', 'bin', 'piper')], check=True)
        os.unlink(t.name)
        for k in zmiana:
            pam[str(k)] = tekst_klucz(rows[k][1])
        zmiana = []
    json.dump(pam, open(pam_p, 'w', encoding='utf-8'), indent=0)

    # archiwum jak na karcie, potem klipy po obróbce z niego
    en = G.Gid(open(gid, 'rb').read())
    with tempfile.TemporaryDirectory() as tmp:
        pl_gid = os.path.join(tmp, 'pl.GID')
        if a.wav_dir:                     # paczka: jej nagrania, brakujące z Pipera (jak w kreatorze)
            razem = os.path.join(tmp, 'wavs')
            os.makedirs(razem)
            for d in (wavs, a.wav_dir):
                for f in os.listdir(d) if os.path.isdir(d) else []:
                    if f[:3].isdigit() and f.endswith('.wav'):
                        shutil.copy2(os.path.join(d, f), os.path.join(razem, f))
            wavs = razem
            if a.tsv_paczki and os.path.exists(a.tsv_paczki):
                for k, (e, t) in G.load_tsv(a.tsv_paczki).items():
                    if t:
                        rows[k] = (rows.get(k, (e, ''))[0], t)
        brak = [k for k, (_, pl) in rows.items() if pl and not os.path.exists(os.path.join(wavs, '%03d.wav' % k))]
        if brak:
            sys.exit('brak nagrań dla %d klipów (%s...) - uruchom z --synteza' % (len(brak), brak[:8]))
        if G.main(['build', gid, '--tsv', tsv, '--wav-dir', wavs, '-o', pl_gid]) != 0:
            sys.exit('składanie archiwum głosu nie wyszło')
        pl = G.Gid(open(pl_gid, 'rb').read())
    for jez, g in (('pl', pl), ('en', en)):
        d = os.path.join(a.wynik, jez)
        os.makedirs(d, exist_ok=True)
        for k in range(g.nsnd):
            p = os.path.join(d, '%03d.wav' % k)
            pcm = g.pcm(k)
            if jez == 'pl' or not os.path.exists(p):
                tmpw = p + '.tmp'
                G.write_wav(tmpw, pcm)
                os.replace(tmpw, p)

    fr = []
    for n in range(en.nphr):
        sl = pl.phrase(n)
        if not any(sl):
            continue
        sek = [('p', w & 0xffff) if w & 0x80000000 else ('k', pl.sound_index(w)) for w in sl if w]
        fr.append([n, [[t, v] for t, v in sek]])
    klipy = {k: [e, p] for k, (e, p) in rows.items()}
    strona = STRONA.replace('/*DANE*/', 'const FR=%s;\nconst KL=%s;\nconst ZM=%s;' % (
        json.dumps(fr, separators=(',', ':')), json.dumps(klipy, ensure_ascii=False, separators=(',', ':')),
        json.dumps(zmiana)))
    open(os.path.join(a.wynik, 'index.html'), 'w', encoding='utf-8').write(strona)
    print('%d komunikatów, %d klipów -> %s' % (len(fr), pl.nsnd, os.path.join(a.wynik, 'index.html')))


STRONA = r'''<!DOCTYPE html>
<html lang="pl"><head><meta charset="utf-8"><title>Lektor - odsłuch komunikatów</title>
<style>
body{font:14px system-ui,sans-serif;margin:0;background:#11151a;color:#dde3ea}
header{position:sticky;top:0;background:#1b2128;padding:10px 14px;display:flex;gap:10px;align-items:center;flex-wrap:wrap;border-bottom:1px solid #2c343d}
input,select,button{font:inherit;background:#252d36;color:inherit;border:1px solid #3a444f;border-radius:4px;padding:4px 8px}
button{cursor:pointer}button:hover{background:#303a45}
table{border-collapse:collapse;width:100%}td{padding:5px 10px;border-bottom:1px solid #222a32;vertical-align:top}
td.n{color:#7d8a97;width:4em;text-align:right}td.b{white-space:nowrap;width:7em}
.en{color:#8b98a5}.k{border-radius:3px;padding:0 2px}.k:hover{background:#2c3a48;cursor:pointer}.p{color:#5f6b77;font-size:12px}
tr.gra{background:#1d2a36}.zm{color:#e0a040}
</style></head><body>
<header><b>Lektor PL</b>
<input id="q" placeholder="szukaj (tekst PL albo EN, numer komunikatu, #klip)" size="40">
<label><input type="checkbox" id="tl"> tylko z polskimi klipami</label>
<label><input type="checkbox" id="pz"> pauzy z tabeli</label>
<span id="ile"></span><button id="stop">stop</button>
<span class="zm" id="zm"></span></header>
<table id="t"></table>
<script>
/*DANE*/
const t=document.getElementById('t'),q=document.getElementById('q'),tl=document.getElementById('tl'),pz=document.getElementById('pz');
pz.checked=true;
if(ZM.length)document.getElementById('zm').textContent='niezsyntezowane klipy: '+ZM.join(', ')+' (uruchom z --synteza)';
let gra=null,gen=0;
function opis(sek,j){return sek.map(([ty,v])=>ty=='p'?'<span class="p">['+v+' ms]</span>':
 '<span class="k" data-k="'+v+'" title="klip #'+v+'">'+(esc((KL[v]||['',''])[j]||(KL[v]||['',''])[0])||'#'+v)+'</span>').join(' ');}
function esc(s){return s.replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));}
function maPl(sek){return sek.some(([ty,v])=>ty=='k'&&KL[v]&&KL[v][1]);}
function rysuj(){
 const s=q.value.trim().toLowerCase();let h='',n=0;
 for(const [nr,sek] of FR){
  if(tl.checked&&!maPl(sek))continue;
  const tpl=sek.filter(x=>x[0]=='k').map(x=>(KL[x[1]]||['',''])[1]).join(' ').toLowerCase();
  const ten=sek.filter(x=>x[0]=='k').map(x=>(KL[x[1]]||['',''])[0]).join(' ').toLowerCase();
  if(s&&!(tpl.includes(s)||ten.includes(s)||String(nr)==s||(s[0]=='#'&&sek.some(x=>x[0]=='k'&&'#'+x[1]==s))))continue;
  if(++n>400)continue;
  h+='<tr data-n="'+nr+'"><td class="n">'+nr+'</td><td class="b"><button data-j="pl">PL ▶</button> <button data-j="en">EN</button></td><td>'+opis(sek,1)+'<div class="en">'+opis(sek,0)+'</div></td></tr>';
 }
 t.innerHTML=h;document.getElementById('ile').textContent=n+' komunikatów'+(n>400?' (pokazane 400, zawęź szukanie)':'');
}
function stop(){gen++;if(gra){gra.pause();gra=null;}document.querySelectorAll('tr.gra').forEach(r=>r.classList.remove('gra'));}
async function graj(sek,j,tr){
 stop();const my=gen;if(tr)tr.classList.add('gra');
 for(const [ty,v] of sek){
  if(my!=gen)return;
  if(ty=='p'){if(pz.checked)await new Promise(r=>setTimeout(r,v));continue;}
  await new Promise(r=>{gra=new Audio(j+'/'+String(v).padStart(3,'0')+'.wav');gra.onended=r;gra.onerror=r;gra.play().catch(r);});
 }
 if(my==gen&&tr)tr.classList.remove('gra');
}
t.addEventListener('click',e=>{
 const b=e.target.closest('button'),k=e.target.closest('.k');
 if(b){const tr=b.closest('tr');graj(FR.find(f=>f[0]==tr.dataset.n)[1],b.dataset.j,tr);}
 else if(k){const pl=!k.closest('.en');graj([['k',+k.dataset.k]],pl?'pl':'en',null);}
});
document.getElementById('stop').onclick=stop;
q.oninput=rysuj;tl.onchange=rysuj;rysuj();
</script></body></html>
'''

if __name__ == '__main__':
    main()
