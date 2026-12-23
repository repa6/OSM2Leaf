import math, numpy as np, cairocffi as cairo
from PIL import Image, ImageDraw, ImageFont
W,H=800,480
LINE=(176,186,128); TXT=(220,224,200); DIM=(150,158,118)
CARD=(132,108,70); CARDE=(150,124,84); INK=(24,20,14); BG0=(10,11,8); POZ=(30,33,23)
c=np.array(Image.open('/home/claude/leafmod/zasoby/animacje/tlo.png').split()[-1].resize((W,H)))>110
bgarr=np.zeros((H,W,3),np.uint8); bgarr[:]=BG0; bgarr[c]=POZ
F='/usr/share/fonts/truetype/google-fonts/ofl/firasans/FiraSans-'
fH=ImageFont.truetype(F+'Bold.ttf',48); fM=ImageFont.truetype(F+'Regular.ttf',32)
fT=ImageFont.truetype(F+'Bold.ttf',72); fJ=ImageFont.truetype(F+'Medium.ttf',40)
fS=ImageFont.truetype('/usr/share/fonts/truetype/google-fonts/ofl/comicrelief/ComicRelief-Bold.ttf',34)
ease=lambda x:0 if x<=0 else 1 if x>=1 else 0.5-0.5*math.cos(math.pi*x)
mix=lambda a,b,f:tuple(int(x+(y-x)*f) for x,y in zip(a,b))
# harmonogram: (liczba klatek, ms na klatkę, faza)
PLAN=[(1,400,'start'),(6,100,'kiwa'),(6,70,'how'),(5,120,'cisza'),(5,80,'elektryk'),
      (4,120,'opuszcza'),(4,70,'dzieki'),(3,70,'jedz')]
SIGN=Image.new('RGBA',(320,240),(0,0,0,0)); dl=ImageDraw.Draw(SIGN)
dl.rounded_rectangle([10,10,310,220],radius=3,fill=CARD+(255,),outline=LINE+(255,),width=3)
for i,w in enumerate(('SKOLSTREJK','FÖR','KLIMATET')):
    tw=dl.textlength(w,font=fS); dl.text((160-tw/2,38+i*48),w,font=fS,fill=INK+(255,))
def sign(im,ang,dy):
    # karton na kiju, obrót wokół dłoni (dół kija)
    lay=Image.new('RGBA',(W,H),(0,0,0,0)); d=ImageDraw.Draw(lay)
    PX,PY=215,455+dy; L=300
    a=math.radians(ang); tx,ty=PX+L*math.sin(a),PY-L*math.cos(a)
    d.line([(PX,PY),(tx,ty)],fill=CARDE+(255,),width=6)
    s=SIGN.rotate(-ang,resample=Image.BICUBIC,expand=True)
    cx,cy=PX+(L-105)*math.sin(a),PY-(L-105)*math.cos(a)
    lay.alpha_composite(s,(int(cx-s.width/2),int(cy-s.height/2)))
    im.paste(lay,(0,0),lay)
def typ(d,txt,x,y,font,col,f):
    if f<=0: return
    n=len(txt) if f>=1 else int(len(txt)*f)+1
    d.text((x,y),txt[:n],font=font,fill=col)
frames=[];durs=[];tms=0
for n,ms,faza in PLAN:
    for i in range(n):
        frames.append((faza,(i+1)/n,tms)); durs.append(ms); tms+=ms
durs.append(5000-sum(durs)); frames.append(('koniec',1,tms))
FAZY=[p[2] for p in PLAN]
def done(f): return FAZY.index(f)
out=[]
for faza,p,t in frames:
    k=len(FAZY) if faza=='koniec' else FAZY.index(faza)
    f=lambda name: 1.0 if k>FAZY.index(name) else (p if k==FAZY.index(name) else 0.0)
    im=Image.fromarray(bgarr.copy()).convert('RGBA'); d=ImageDraw.Draw(im)
    sw=3.2*math.sin(2*math.pi*t/1100)               # kiwanie
    lo=ease(f('opuszcza'))
    ang=sw*(1-lo)+(-16)*lo; dy=45*lo
    sign(im,ang,dy)
    typ(d,'HOW DARE YOU…',400,92,fH,TXT,f('how'))
    typ(d,'…a, to elektryk.',404,160,fM,DIM,f('elektryk'))
    fd=ease(f('dzieki'))
    if fd>0: d.text((400,222),'DZIĘKUJĘ,',font=fT,fill=mix(BG0,LINE,fd))
    typ(d,'możesz jechać!',404,312,fJ,TXT,f('jedz'))
    out.append(im.convert('RGB'))
import os; os.makedirs('frames_v2',exist_ok=True)
for i,im in enumerate(out): im.save('frames_v2/f%02d.png'%i)
print(len(out),durs,sum(durs))
open('durs_v2.txt','w').write(','.join(map(str,durs)))
out[0].save('podglad_v2.gif',save_all=True,append_images=out[1:],duration=durs,loop=0)
sh=Image.new('RGB',(800,240))
for i,k in enumerate((0,4,10,15,20,25,29,34)): sh.paste(out[k].resize((200,120)),((i%4)*200,(i//4)*120))
sh.save('sheet_v2.png'); out[-1].save('last_v2.png')
