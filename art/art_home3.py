# Home screen with a Games tile and room for favorites beside it. Usage: art_home3.py <art.py> <Outfit.ttf> <image dir> <header>
import sys,os
exec(open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'art_home2.py')).read().split('\nhome=BG.copy()\n')[0])
RECT[0]=(40,48,184,216)
RECT[2:]=[(40+i*112,264,112,124) for i in range(5)]
NAMES[2:]=["Play Disc","Wi-Fi","Homebrew","Update","Wii Menu"]
def icon(d,i,cx,cy,c,hole):
    if i!=5: return icon0(d,min(i-1,4),cx,cy,c,hole)
    s=S # an arrow coming down into a tray
    d.rounded_rectangle((cx-3*s,cy-19*s,cx+3*s,cy+2*s),radius=2*s,fill=c); d.polygon([(cx-12*s,cy-3*s),(cx+12*s,cy-3*s),(cx,cy+9*s)],fill=c)
    d.rounded_rectangle((cx-19*s,cy+13*s,cx+19*s,cy+18*s),radius=2*s,fill=c); d.rounded_rectangle((cx-19*s,cy+5*s,cx-14*s,cy+18*s),radius=2*s,fill=c); d.rounded_rectangle((cx+14*s,cy+5*s,cx+19*s,cy+18*s),radius=2*s,fill=c)
def big(i,on):
    x,y,w,h=RECT[0]; im=BG.crop((x,y,x+w,y+h)).resize((w*S,h*S)).convert('RGB'); ww,hh=w*S,h*S
    box=(M*S,M*S,ww-M*S,hh-M*S); r=20*S
    if on:
        g=rr(ww,hh,box,r).filter(ImageFilter.GaussianBlur(5*S)); im.paste(Image.new('RGB',(ww,hh),(255,170,90)),(0,0),g.point(lambda v:int(v*.75)))
    face=grad(ww,hh,(255,120,84),(196,44,122)) if on else grad(ww,hh,(142,58,78),(94,30,84)); f=face.copy(); col=CREAM if on else (236,206,208)
    for a,b,k,ang,cx,cy in [((64,156,190),(34,74,140),0,-14,58,90),((120,204,160),(40,120,128),2,14,126,90),((250,196,84),(226,112,60),1,-1,92,82)]:
        c=case(a,b,k); c=c.resize((c.width*82//100,c.height*82//100),Image.LANCZOS).rotate(-ang,expand=True,resample=Image.BICUBIC)
        sh=Image.new('RGBA',(c.width+40*S,c.height+40*S),(20,6,30,0)); al=Image.new('L',sh.size); al.paste(c.getchannel('A').point(lambda v:int(v*.5)),(20*S,20*S)); sh.putalpha(al.filter(ImageFilter.GaussianBlur(5*S)))
        px,py=round(cx*S-c.width/2),round(cy*S-c.height/2); f.paste(sh,(px-20*S,py-14*S),sh); f.paste(c,(px,py),c)
    a=np.zeros((hh,ww)); yy=np.arange(hh)/S; a[:]=np.clip((yy-112)/34,0,1)[:,None]*255; f.paste(face,(0,0),Image.fromarray(a.astype('uint8')))
    if not on: f=Image.blend(f,face,.30)
    ImageDraw.Draw(f).text((w/2*S,176*S),"Games",font=F0(36,700),fill=col,anchor='mm')
    im.paste(f,(0,0),rr(ww,hh,box,r))
    if on: ImageDraw.Draw(im).rounded_rectangle(box,radius=r,outline=(255,236,200),width=3*S)
    return im.resize((w,h),Image.LANCZOS)
def pic(i,on): return big(i,on) if i==0 else tile(i,on)
home=BG.copy()
for i in (0,2,3,4,5,6): home.paste(pic(i,0),RECT[i][:2])
home.save(f'{out}/home_bg.png')
for i in (0,2,3,4,5,6): pic(i,1).save(f'{out}/home_on{i}.png')
RECT[1]=(228,62,412,188) # the favorites
t=open(hdr).read().split('#define TILES')[0].split('static const short tileRect')[0]
open(hdr,'w').write(t+'#define TILES 7\nstatic const short tileRect[TILES][4]={%s};\n'%','.join('{%d,%d,%d,%d}'%r for r in RECT))
