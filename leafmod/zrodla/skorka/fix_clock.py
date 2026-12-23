"""Tło zegara na mapie (obrazek RGB565 nr 1583, 8x54, rozciągany) z fabrycznej skórki:
ramkę zegara rysuje program z własnej pamięci, zawsze niebieską, więc wypełnienie musi do niej pasować."""
import sys,os,io,zlib,array
sys.path.insert(0,os.path.expanduser('~/leaf/OSM2Leaf/tools'))
import skin_recolour as R
from PIL import Image
src,fab,dst=sys.argv[1:4]
O=open(src,'rb').read(); F=open(fab,'rb').read(); IF=R.images(F)
def png(n):
    _,o,fmt,w,h,ln=IF[n]; b=F[o+4:o+4+ln]
    if b[:8]==R.PNG_SIG: return b
    a=array.array('H'); a.frombytes(zlib.decompress(b))
    im=Image.new('RGB',(w,h)); im.putdata([((v>>11)<<3,((v>>5)&63)<<2,(v&31)<<3) for v in a])
    out=io.BytesIO(); im.save(out,'PNG'); return out.getvalue()
new,st=R.recolour(O,None,{1583:png(1583)}); open(dst,'wb').write(new); print(st)
