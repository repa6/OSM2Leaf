import math, numpy as np
from PIL import Image, ImageDraw, ImageFont
W,H,SS=800,480,3
# tło jak w oliwkowej skórce: prawie czarne z poziomicami
c=np.array(Image.open('/home/claude/icons/c.png').split()[-1].resize((W,H)))>110
bg=np.zeros((H,W,3),np.uint8); bg[:]=(10,11,8); bg[c]=(30,33,23)
BG=Image.fromarray(bg)
LINE=(176,186,128); FILL=(48,54,30); VEIN=(120,130,80); TXT=(220,224,200); DIM=(130,138,100)
F1=ImageFont.truetype('/home/claude/ext/b612/fonts/ttf/B612-Bold.ttf',64*SS)
F2=ImageFont.truetype('/home/claude/ext/b612/fonts/ttf/B612-Regular.ttf',20*SS)
CX,CY=400,190            # środek liścia
ANG=math.radians(-35)    # nachylenie
def rot(x,y):
    return (CX+(x*math.cos(ANG)-y*math.sin(ANG)))*SS,(CY+(x*math.sin(ANG)+y*math.cos(ANG)))*SS
# obrys liścia: dwa łuki od nasady (-L) do czubka (+L)
L,Wd=120,58
def outline(n=180):
    up=[(L*math.cos(math.pi*(1-t)), Wd*math.sin(math.pi*t)*(1-0.25*t)) for t in np.linspace(0,1,n)]
    dn=[(L*math.cos(math.pi*t), -Wd*math.sin(math.pi*t)*(0.75+0.25*t)) for t in np.linspace(0,1,n)]
    return up+dn[1:]
OUT=outline()
STEM=[(-L-34+t*34,6*math.sin(t*1.6)) for t in np.linspace(0,1,20)]
VEINS=[]
for k,x0 in enumerate(np.linspace(-80,70,6)):
    s=1 if k%2==0 else -1
    for side in (1,-1):
        VEINS.append([(x0+t*34,side*t*(Wd*0.72)*(1-((x0+60)/220)**2)) for t in np.linspace(0,1,8)])
def path(d,pts,frac,width,col):
    n=max(2,int(len(pts)*frac))
    if frac<=0: return
    d.line([rot(*p) for p in pts[:n]],fill=col,width=width*SS,joint='curve')
def frame(p_out,p_fill,p_vein,p_txt,p_bar):
    im=Image.new('RGB',(W*SS,H*SS)); im.paste(BG.resize((W*SS,H*SS),Image.NEAREST)); d=ImageDraw.Draw(im)
    if p_fill>0:
        col=tuple(int(10+(c-10)*p_fill) for c in FILL)
        d.polygon([rot(*p) for p in OUT],fill=col)
    if p_vein>0:
        path(d,[(-L,0),(L*0.92,0)],p_vein,3,VEIN)
        for v in VEINS: path(d,v,min(1,max(0,p_vein*1.6-0.3)),2,VEIN)
    path(d,STEM,min(1,p_out*3),4,LINE)
    path(d,OUT,p_out,4,LINE)
    if p_txt>0:
        col=tuple(int(10+(c-10)*p_txt) for c in TXT)
        t='LEAF'; w=d.textlength(t,font=F1)
        d.text(((W*SS-w)/2,335*SS),t,font=F1,fill=col)
    if p_bar>0:
        bw=int(260*p_bar)
        d.rectangle([(400-bw)*SS,(420)*SS,(400+bw)*SS,(423)*SS],fill=LINE)
        if p_bar>=1:
            t='ZERO EMISSION'; w=d.textlength(t,font=F2)
            d.text(((W*SS-w)/2,436*SS),t,font=F2,fill=DIM)
    return im.resize((W,H),Image.LANCZOS)
ease=lambda x:0 if x<=0 else 1 if x>=1 else 0.5-0.5*math.cos(math.pi*x)
frames=[]
for k in range(35):
    t=(k-1)/32 if k>0 else -1            # 1..33 -> 0..1, 34 = koniec
    if k==34: t=1
    frames.append(frame(ease(t/0.45), ease((t-0.35)/0.3), ease((t-0.45)/0.35), ease((t-0.65)/0.3), ease((t-0.75)/0.25)))
for k,f in enumerate(frames): f.save(f'frames/f{k:02d}.png')
durs=[400]+[70]*33+[2290]
frames[0].save('podglad.gif',save_all=True,append_images=frames[1:],duration=durs,loop=0)
s=Image.new('RGB',(800,480*0+600)); 
sheet=Image.new('RGB',(4*200,2*120))
for i,k in enumerate((5,12,18,22,26,29,32,34)): sheet.paste(frames[k].resize((200,120)),((i%4)*200,(i//4)*120))
sheet.save('sheet.png'); frames[34].save('last.png')
