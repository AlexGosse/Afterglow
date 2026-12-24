# Draws the menu and writes it as YUY2 data for the Wii framebuffer.
# Text uses the Outfit font (SIL Open Font License); pass its path as argv[1].
import sys, math
from PIL import Image, ImageDraw, ImageFont, ImageFilter
import numpy as np
W,H,S=640,480,3
FONT=sys.argv[1] if len(sys.argv)>1 else 'Outfit.ttf'
def F(n,w=600):
    f=ImageFont.truetype(FONT,round(n*S)); f.set_variation_by_axes([w]); return f
CREAM=(255,244,226); INK=(24,14,38)
RECT=[(40,48,560,214),(40,262,186,124),(226,262,186,124),(412,262,188,124)]
CAP=(60,398,520,32); M=9
stops=[(0,(18,10,34)),(.45,(44,20,66)),(.8,(86,34,82)),(1,(120,50,80))]
def row(y):
    t=y/(H-1)
    for (a,c),(b,d) in zip(stops,stops[1:]):
        if t<=b: k=(t-a)/(b-a); return tuple(c[i]+(d[i]-c[i])*k for i in range(3))
rows=np.array([row(y) for y in range(H)])
BG=Image.fromarray(np.repeat(rows[:,None,:],W,1).round().astype('uint8'))
def grad(w,h,a,b,ang=.6):
    y,x=np.mgrid[0:h,0:w]; t=np.clip((x/w*ang+y/h*(1-ang)),0,1)[...,None]
    return Image.fromarray((np.array(a)*(1-t)+np.array(b)*t).astype('uint8'))
def rr(w,h,box,r):
    m=Image.new('L',(w,h)); ImageDraw.Draw(m).rounded_rectangle(box,radius=r,fill=255); return m
def case(col,col2,kind):
    w,h=92*S,128*S; im=grad(w,h,col,col2,.3).convert('RGB'); d=ImageDraw.Draw(im,'RGBA')
    if kind==0:
        for i in range(5): d.ellipse((w*.5-(70-i*13)*S,h*.62-(70-i*13)*S,w*.5+(70-i*13)*S,h*.62+(70-i*13)*S),fill=(255,255,255,38))
    elif kind==1:
        for i in range(-3,7): d.polygon([(i*28*S,h),(i*28*S+13*S,h),(i*28*S+83*S,0),(i*28*S+70*S,0)],fill=(255,255,255,34))
    else:
        d.polygon([(0,h),(w*.38,h*.42),(w*.62,h*.7),(w*.78,h*.55),(w,h*.8),(w,h)],fill=(20,10,40,120)); d.ellipse((w*.55,h*.16,w*.82,h*.16+w*.27),fill=(255,250,220,230))
    d.rectangle((0,0,7*S,h),fill=(0,0,0,60)); im=im.convert('RGBA'); im.putalpha(rr(w,h,(0,0,w-1,h-1),7*S)); return im
def icon(d,k,cx,cy,c,hole):
    s=S
    if k==1:
        d.polygon([(cx-21*s,cy+1*s),(cx,cy-19*s),(cx+21*s,cy+1*s)],fill=c); d.rounded_rectangle((cx-14*s,cy-4*s,cx+14*s,cy+18*s),radius=3*s,fill=c); d.rounded_rectangle((cx-4.5*s,cy+5*s,cx+4.5*s,cy+19*s),radius=2*s,fill=hole)
    elif k==2:
        for x,y in ((-17,-17),(2,-17),(-17,2),(2,2)): d.rounded_rectangle((cx+x*s,cy+y*s,cx+(x+15)*s,cy+(y+15)*s),radius=4*s,fill=c)
    elif k==91:
        d.ellipse((cx-19*s,cy-19*s,cx+19*s,cy+19*s),fill=c); d.ellipse((cx-7*s,cy-7*s,cx+7*s,cy+7*s),fill=hole); d.ellipse((cx-3*s,cy-3*s,cx+3*s,cy+3*s),fill=c)
    elif k==92:
        for r in(20,12.5): d.arc((cx-r*s,cy+10*s-r*s*1.35,cx+r*s,cy+10*s+r*s*1.35),222,318,fill=c,width=round(5*s))
        d.ellipse((cx-4.5*s,cy+5*s,cx+4.5*s,cy+14*s),fill=c)
    else:
        for i,x in enumerate((-13,0,13)):
            d.rounded_rectangle((cx+(x-2)*s,cy-18*s,cx+(x+2)*s,cy+18*s),radius=2*s,fill=c); y=cy+(-7,8,-2)[i]*s
            d.ellipse((cx+(x-6)*s,y-6*s,cx+(x+6)*s,y+6*s),fill=c)
NAMES=["Games","Wii Menu","Homebrew","Tools"]
def tile(i,on):
    x,y,w,h=RECT[i]; im=BG.crop((x,y,x+w,y+h)).resize((w*S,h*S)).convert('RGB'); ww,hh=w*S,h*S
    box=(M*S,M*S,ww-M*S,hh-M*S); r=(20 if i==0 else 16)*S
    if on:
        g=rr(ww,hh,box,r).filter(ImageFilter.GaussianBlur(5*S)); im.paste(Image.new('RGB',(ww,hh),(255,170,90)),(0,0),g.point(lambda v:int(v*.75)))
    if i==0: face=grad(ww,hh,(255,120,84),(196,44,122)) if on else grad(ww,hh,(142,58,78),(94,30,84))
    else: face=Image.new('RGB',(ww,hh),CREAM) if on else grad(ww,hh,(82,50,104),(68,38,92))
    f=face.copy()
    if i==0:
        d=ImageDraw.Draw(f); cases=[((64,156,190),(34,74,140),0,-15,316,34),((250,196,84),(226,112,60),1,-2,386,22),((120,204,160),(40,120,128),2,11,452,32)]
        for a,b,k,ang,px,py in cases:
            c=case(a,b,k).rotate(-ang,expand=True,resample=Image.BICUBIC)
            sh=Image.new('RGBA',c.size,(20,6,30,0)); sh.putalpha(c.getchannel('A').point(lambda v:int(v*.45)).filter(ImageFilter.GaussianBlur(4*S)))
            f.paste(sh,((px-40+4)*S,(py+7)*S),sh); f.paste(c,((px-40)*S,py*S),c)
        col=CREAM if on else (236,206,208)
        d.text((38*S,97*S),"Games",font=F(56,700),fill=col,anchor='lm')
        if not on:
            f=Image.blend(f,face,.30); ImageDraw.Draw(f).text((38*S,97*S),"Games",font=F(56,700),fill=col,anchor='lm')
    else:
        d=ImageDraw.Draw(f); c=INK if on else (240,226,240); icon(d,i,ww/2,47*S,c,CREAM if on else (74,44,97))
        d.text((ww/2,90*S),NAMES[i],font=F(17.5,650),fill=c,anchor='mm')
    im.paste(f,(0,0),rr(ww,hh,box,r))
    if on: ImageDraw.Draw(im).rounded_rectangle(box,radius=r,outline=(255,236,200),width=3*S)
    return im.resize((w,h),Image.LANCZOS)
def cap(s,col=(246,224,232)):
    x,y,w,h=CAP; im=BG.crop((x,y,x+w,y+h)).resize((w*S,h*S)); ImageDraw.Draw(im).text((w*S/2,h*S/2),s,font=F(18,500),fill=col,anchor='mm'); return im.resize((w,h),Image.LANCZOS)
def yuy2(im):
    a=np.asarray(im.convert('RGB')).astype(float); r,g,b=a[...,0],a[...,1],a[...,2]
    y=16+(65.738*r+129.057*g+25.064*b)/256; u=128+(-37.945*r-74.494*g+112.439*b)/256; v=128+(112.439*r-94.154*g-18.285*b)/256
    o=np.empty((a.shape[0],a.shape[1]*2)); o[:,0::4]=y[:,0::2];o[:,2::4]=y[:,1::2]
    o[:,1::4]=(u[:,0::2]+u[:,1::2])/2;o[:,3::4]=(v[:,0::2]+v[:,1::2])/2; return o.round().clip(0,255).astype('uint8').tobytes()
E1=(255,190,150)
caps=[("Everything on your USB drive and SD card",None),("The original Wii Menu",None),("The Homebrew Channel",None),("Backup and recovery with BootMii",None),
 ("Starting Games. Press any button to stay here.",None),("Original BootMii screen not found on the SD card",E1),("The SD card could not be read",E1),("That didn't start. Turn the Wii off and try again.",E1)]
parts=[('art_rows',BG.crop((0,0,2,H)))]+[(f'art_off{i}',tile(i,0)) for i in range(4)]+[(f'art_on{i}',tile(i,1)) for i in range(4)]+[(f'art_cap{i}',cap(s) if c is None else cap(s,c)) for i,(s,c) in enumerate(caps)]
with open('art.S','w') as f:
    f.write('.section .rodata\n')
    for n,im in parts: open(n+'.yuv','wb').write(yuy2(im)); f.write(f'.balign 32\n.globl {n}\n{n}: .incbin "{n}.yuv"\n')
with open('art.h','w') as f:
    f.write('#define TILES 4\n#define CAPTIONS %d\n#define TILE_RECTS {%s}\n#define CAP_RECT {%s}\n'%(len(caps),','.join('{%d,%d,%d,%d}'%r for r in RECT),'%d,%d,%d,%d'%CAP)+''.join(f'extern const unsigned char {n}[];\n' for n,_ in parts))

im=BG.copy()
for i in range(4): im.paste(tile(i,i==1),RECT[i][:2])
im.save('preview.png')
