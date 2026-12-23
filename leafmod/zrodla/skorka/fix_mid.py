"""oliwka.skn -> oliwka2.skn: środkowe (rozciągane) kawałki pasków odtworzone z krawędzi lewego kawałka."""
import sys,io,os
sys.path.insert(0,os.path.expanduser('~/leaf/OSM2Leaf/tools'))
import skin_recolour as R
import numpy as np
from PIL import Image
src,dst=sys.argv[1],sys.argv[2]
O=open(src,'rb').read(); IO=R.images(O)
LEFT=[21,30,33,63,66,72,75,115,121,124,127,133,136,139]
def arr(n):
    _,o,fmt,w,h,ln=IO[n]; return np.array(Image.open(io.BytesIO(O[o+4:o+4+ln])).convert('RGBA'))
repl={}
for L in LEFT:
    a=arr(L); c=arr(L+1)
    assert c.shape[0]==a.shape[0]
    mid=np.repeat(a[:,-1:,:],c.shape[1],axis=1)
    b=io.BytesIO(); Image.fromarray(mid,'RGBA').save(b,'PNG'); repl[L+1]=b.getvalue()
new,st=R.recolour(O,None,repl); open(dst,'wb').write(new); print(st)
