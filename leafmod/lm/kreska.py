"""Rysunek kreskowy (PNG) -> wektorowe ścieżki: szkielet, łączenie przerw, wygładzanie."""
import numpy as np, cv2
from PIL import Image
from skimage.morphology import skeletonize

NB=[(-1,-1),(-1,0),(-1,1),(0,-1),(0,1),(1,-1),(1,0),(1,1)]

def maska(path, prog=None):
    a=np.array(Image.open(path).convert('RGBA')).astype(np.float32)
    g=a[...,:3].mean(-1)*(a[...,3]/255)+255*(1-a[...,3]/255)
    jasne=np.median(g)>128                  # ciemne linie na jasnym tle (albo odwrotnie)
    if not jasne: g=255-g
    if prog is None: prog=190
    m=g<prog
    # usuń długie poziome linie (droga/podłoże): wiersz z ciągłym odcinkiem >60% szerokości rysunku
    ys,xs=np.nonzero(m); w=xs.max()-xs.min()+1
    for y in range(m.shape[0]):
        r=m[y]; best=cur=0
        for v in r:
            cur=cur+1 if v else 0; best=max(best,cur)
        if best>0.6*w: m[max(0,y-1):y+2]=False
    # usuń drobny szum
    n,lab,st,_=cv2.connectedComponentsWithStats(m.astype(np.uint8),8)
    for i in range(1,n):
        if st[i,cv2.CC_STAT_AREA]<6: m[lab==i]=False
    return m

def lancuchy(m):
    sk=skeletonize(m); P=set(zip(*np.nonzero(sk)))
    deg={p:sum((p[0]+dy,p[1]+dx) in P for dy,dx in NB) for p in P}
    used=set(); out=[]
    def walk(s,n):
        ch=[s,n]; used.add(frozenset((s,n))); prev,cur=s,n
        while deg[cur]==2:
            nx=[q for q in ((cur[0]+dy,cur[1]+dx) for dy,dx in NB) if q in P and q!=prev and frozenset((cur,q)) not in used]
            if not nx: break
            prev,cur=cur,nx[0]; used.add(frozenset((prev,cur))); ch.append(cur)
        return ch
    for s in [p for p in P if deg[p]!=2]+[p for p in P if deg[p]==2]:
        for dy,dx in NB:
            n=(s[0]+dy,s[1]+dx)
            if n in P and frozenset((s,n)) not in used: out.append(walk(s,n))
    return [np.array([(x,y) for y,x in c],float) for c in out if len(c)>=2]

def _kier(c,koniec,k=6):
    c=c if koniec else c[::-1]; k=min(k,len(c)-1)
    v=c[-1]-c[-1-k]; return v/(np.linalg.norm(v)+1e-9)

def scal(ch, prog_kat=0.6, odl=2.5):
    """Łączy łańcuchy, których końce się stykają i idą w tym samym kierunku."""
    ch=list(ch); zmiana=True
    while zmiana:
        zmiana=False; ch.sort(key=len,reverse=True)
        for i in range(len(ch)):
            best=None
            for j in range(len(ch)):
                if i==j: continue
                for ki,ci in ((True,ch[i]),(False,ch[i][::-1])):
                    for kj,cj in ((True,ch[j]),(False,ch[j][::-1])):
                        # ci kończy się, cj zaczyna (cj odwrócone gdy kj False)
                        a=ci; b=cj[::-1] if kj else cj
                        if np.linalg.norm(a[-1]-b[0])>odl: continue
                        if len(a)<3 or len(b)<3: s=0.0
                        else: s=float(np.dot(_kier(a,True),_kier(b[::-1],True)*-1))
                        if s>prog_kat and (best is None or s>best[0]): best=(s,j,a,b)
            if best:
                _,j,a,b=best; nowy=np.vstack([a,b[1:]])
                ch=[c for k,c in enumerate(ch) if k not in (i,j)]+[nowy]; zmiana=True; break
    return ch

def domknij(ch, odl=7.0):
    """Wolny koniec łańcucha blisko innej linii -> przedłuż do najbliższego punktu."""
    pts=np.vstack(ch); own=np.concatenate([np.full(len(c),i) for i,c in enumerate(ch)])
    out=[]
    for i,c in enumerate(ch):
        c=c.copy()
        for koniec in (0,-1):
            e=c[koniec]
            d=np.linalg.norm(pts-e,axis=1); d[own==i]=1e9
            # własny łańcuch też może się domykać (pętla), ale nie z sąsiednimi punktami
            if len(c)>20:
                dd=np.linalg.norm(c-e,axis=1); idx=np.arange(len(c))
                far=np.abs(idx-(0 if koniec==0 else len(c)-1))>15
                dd[~far]=1e9; jj=int(np.argmin(dd))
                if dd[jj]<odl and dd[jj]<d.min(): 
                    c=np.vstack([c[jj][None],c]) if koniec==0 else np.vstack([c,c[jj][None]]); continue
            k=int(np.argmin(d))
            if 1.2<d[k]<odl: c=np.vstack([pts[k][None],c]) if koniec==0 else np.vstack([c,pts[k][None]])
        out.append(c)
    return out

def wygladz(c, okno=5, iter_chaikin=2):
    if len(c)>=okno*2+1:
        k=okno; pad=np.vstack([np.repeat(c[:1],k,0),c,np.repeat(c[-1:],k,0)])
        ker=np.ones(2*k+1)/(2*k+1)
        s=np.stack([np.convolve(pad[:,0],ker,'valid'),np.convolve(pad[:,1],ker,'valid')],1)
        s[0]=c[0]; s[-1]=c[-1]; c=s
    c=cv2.approxPolyDP(c.astype(np.float32).reshape(-1,1,2),0.6,False).reshape(-1,2).astype(float)
    for _ in range(iter_chaikin):
        if len(c)<3: break
        q=0.75*c[:-1]+0.25*c[1:]; r=0.25*c[:-1]+0.75*c[1:]
        n=np.empty((2*len(q),2)); n[0::2]=q; n[1::2]=r; c=np.vstack([c[:1],n,c[-1:]])
    return c

def zszyj(ch, odl=9.0, kat=0.55):
    """Pary wolnych końców skierowanych do siebie -> łączy odcinkiem (np. spód opon po usunięciu drogi)."""
    ch=[c.copy() for c in ch]
    while True:
        konce=[]
        for i,c in enumerate(ch):
            if len(c)<4: continue
            konce.append((i,-1,c[-1],_kier(c,True))); konce.append((i,0,c[0],_kier(c,False)))
        best=None
        for a in range(len(konce)):
            for b in range(a+1,len(konce)):
                i,ei,pi,di=konce[a]; j,ej,pj,dj=konce[b]
                if i==j and len(ch[i])<30: continue
                v=pj-pi; d=np.linalg.norm(v)
                if d<1.5 or d>odl: continue
                v=v/d
                if np.dot(di,v)>kat and np.dot(dj,-v)>kat:
                    sc=d*(2-np.dot(di,v)-np.dot(dj,-v))
                    if best is None or sc<best[0]: best=(sc,i,ei,j,ej)
        if not best: return ch
        _,i,ei,j,ej=best
        if i==j:
            ch[i]=np.vstack([ch[i],ch[i][:1]]); continue      # domknięta pętla
        a=ch[i] if ei==-1 else ch[i][::-1]; b=ch[j] if ej==0 else ch[j][::-1]
        nowy=np.vstack([a,b]); ch=[c for k,c in enumerate(ch) if k not in (i,j)]+[nowy]

def dlugosc(c): return float(np.linalg.norm(np.diff(c,axis=0),axis=1).sum()) if len(c)>1 else 0.0

def kola(path):
    """Wykrywa koła: [(cx,cy,[promienie pełnych pierścieni],promień_cięcia)]."""
    a=np.array(Image.open(path).convert('RGBA')).astype(np.float32)
    g=a[...,:3].mean(-1)*(a[...,3]/255)+255*(1-a[...,3]/255)
    if np.median(g)<=128: g=255-g
    m=g<190; ys,xs=np.nonzero(m)
    h=max(1,np.ptp(ys))
    kand=[]
    for img in (cv2.GaussianBlur((m*255).astype(np.uint8),(5,5),1.5),cv2.GaussianBlur(g.astype(np.uint8),(3,3),1)):
        for p2 in (30,22,16):
            c=cv2.HoughCircles(img,cv2.HOUGH_GRADIENT,dp=1,minDist=h*0.6,param1=80,param2=p2,
                               minRadius=int(h*0.1),maxRadius=int(h*0.35))
            if c is not None: kand+=[tuple(v) for v in c[0]]
    out=[]
    if not kand: return out
    def ostrosc(cx,cy):
        r=np.hypot(xs-cx,ys-cy); gora=np.abs(np.degrees(np.arctan2(ys-cy,xs-cx))-90)>45
        hh=np.bincount(np.round(r[(r<h*0.5)&gora]).astype(int)); return hh.max() if len(hh) else 0
    ref=[]
    cand=[max(((ostrosc(cx+dx,cy+dy),cx+dx,cy+dy) for dx in np.arange(-3,3.5,0.5) for dy in np.arange(-3,3.5,0.5)))
          for cx,cy,_ in kand]
    for best in sorted(cand,reverse=True):
        if all(np.hypot(best[1]-x,best[2]-y)>h*0.3 for _,x,y in ref): ref.append(best)
    c=[[(x,y,0) for _,x,y in ref]]
    for cx,cy,_ in c[0]:
        r=np.hypot(xs-cx,ys-cy); ang=np.degrees(np.arctan2(ys-cy,xs-cx))   # 90 = dół
        gora=np.abs(ang-90)>45
        R=int(h*0.5); hist=np.bincount(np.round(r[(r<R)&gora]).astype(int),minlength=R+1)
        piki=[i for i in range(2,R) if hist[i]>=hist[i-1] and hist[i]>=hist[i+1] and hist[i-1:i+2].sum()>40]
        pelne=[]
        for p in piki:
            sel=(np.abs(r-p)<1.6)&gora; b=np.unique((ang[sel]//10).astype(int))
            n_px=int(sel.sum())
            if len(b)>=25 and n_px>=0.6*2*np.pi*p*0.75: pelne.append(float(np.average(np.arange(p-1,p+2),weights=hist[p-1:p+2]+1e-9)))
        if len(pelne)<1: continue
        dalej=[p for p in piki if p>max(pelne)+2]
        ciecie=(max(pelne)+min(dalej))/2 if dalej else max(pelne)+3
        out.append((float(cx),float(cy),pelne,ciecie))
    return out

def _wytnij(ch, kola):
    out=[]
    for c in ch:
        keep=np.ones(len(c),bool)
        for cx,cy,_,rc in kola: keep&=np.hypot(c[:,0]-cx,c[:,1]-cy)>rc
        start=None
        for i,k in enumerate(list(keep)+[False]):
            if k and start is None: start=i
            if not k and start is not None:
                if i-start>=3: out.append(c[start:i])
                start=None
    return out

def sciezki(path, detal=1.0):
    """detal 1.0 = wszystko; mniej = odrzuca krótkie kreski (w % przekątnej)."""
    m=maska(path); kl=kola(path)
    ch=_wytnij(lancuchy(m),kl); ch=scal(ch); ch=domknij(ch); ch=scal(ch,0.3,1.5); ch=zszyj(ch)
    ys,xs=np.nonzero(m); diag=np.hypot(np.ptp(xs),np.ptp(ys))
    minl=diag*0.035*(1.0/max(detal,0.05)-0.5)
    ch=[c for c in ch if dlugosc(c)>=minl]
    ch=[wygladz(c) for c in ch]
    for cx,cy,pel,_ in kl:
        for r in pel:
            t=np.linspace(-np.pi/2,1.5*np.pi,max(48,int(r*3)))
            ch.append(np.stack([cx+r*np.cos(t),cy+r*np.sin(t)],1))
    allp=np.vstack(ch); x0,y0=allp.min(0); x1,y1=allp.max(0)
    return ch,(x0,y0,x1,y1)
