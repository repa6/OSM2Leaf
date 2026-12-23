"""W obrazkach RGB565 skórki przywraca kolor-klucz przezroczystości 0x03FF tam, gdzie ma go fabryczna skórka."""
import sys,io,os,zlib,array
sys.path.insert(0,os.path.expanduser('~/leaf/OSM2Leaf/tools'))
import skin_recolour as R
from PIL import Image
src,fab,dst=sys.argv[1:4]
O=open(src,'rb').read(); F=open(fab,'rb').read(); IO=R.images(O); IF=R.images(F)
KEY=0x03FF
def px(d,r):
    n,o,fmt,w,h,ln=r; b=d[o+4:o+4+ln]
    if b[:1]!=b'\x78': return None
    raw=zlib.decompress(b)
    if len(raw)!=w*h*2: return None
    a=array.array('H'); a.frombytes(raw); return a
repl={}
for i,(a,f) in enumerate(zip(IO,IF)):
    if a[2]==R.FMT_PNG or O[a[1]+4:a[1]+4+a[5]][:8]==R.PNG_SIG: continue
    po,pf=px(O,a),px(F,f)
    if po is None or pf is None: continue
    bad=[j for j in range(len(pf)) if pf[j]==KEY and po[j]!=KEY]
    if not bad: continue
    for j in bad: po[j]=KEY
    w,h=a[3],a[4]
    im=Image.new('RGB',(w,h)); im.putdata([((v>>11)<<3,((v>>5)&63)<<2,(v&31)<<3) for v in po])
    b=io.BytesIO(); im.save(b,'PNG'); repl[i]=b.getvalue()
    print('obrazek %d %dx%d: przywrócony klucz w %d pikselach'%(i,w,h,len(bad)))
new,st=R.recolour(O,None,repl); open(dst,'wb').write(new); print(st)
