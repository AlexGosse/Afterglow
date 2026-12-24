# Shared drawing code for art_home3.py and art_home4.py. Not run by itself.
import sys,os
exec(open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'art_home.py')).read().split("home=BG.copy()")[0])
RECT=[(40,48,360,216),(400,48,200,216)]+[(40+i*140,264,140,124) for i in range(4)]
NAMES=["Games","Melee","Play Disc","Wi-Fi","Homebrew","Wii Menu"]
icon0=icon
def icon(d,i,*a): icon0(d,i-1,*a)
def big(i,on):
    x,y,w,h=RECT[i]; im=BG.crop((x,y,x+w,y+h)).resize((w*S,h*S)).convert('RGB'); ww,hh=w*S,h*S
    box=(M*S,M*S,ww-M*S,hh-M*S); r=20*S
    if on:
        g=rr(ww,hh,box,r).filter(ImageFilter.GaussianBlur(5*S)); im.paste(Image.new('RGB',(ww,hh),(255,170,90)),(0,0),g.point(lambda v:int(v*.75)))
    if i==0: face=grad(ww,hh,(255,120,84),(196,44,122)) if on else grad(ww,hh,(142,58,78),(94,30,84))
    else: face=grad(ww,hh,(255,186,84),(232,74,70),.25) if on else grad(ww,hh,(136,82,66),(110,36,66),.25)
    f=face.copy(); col=CREAM if on else (236,206,208)
    if i==0:
        for a,b,k,ang,cx,cy in [((64,156,190),(34,74,140),0,-15,98,86),((120,204,160),(40,120,128),2,14,262,86),((250,196,84),(226,112,60),1,-1,180,78)]:
            c=case(a,b,k).rotate(-ang,expand=True,resample=Image.BICUBIC)
            sh=Image.new('RGBA',(c.width+40*S,c.height+40*S),(20,6,30,0)); al=Image.new('L',sh.size); al.paste(c.getchannel('A').point(lambda v:int(v*.5)),(20*S,20*S)); sh.putalpha(al.filter(ImageFilter.GaussianBlur(5*S)))
            px,py=round(cx*S-c.width/2),round(cy*S-c.height/2)
            f.paste(sh,(px-20*S,py-14*S),sh); f.paste(c,(px,py),c)
        # a soft band behind the word keeps it readable over the cases
        m=Image.new('L',(ww,hh)); a=np.zeros((hh,ww)); yy=np.arange(hh)/S; a[:]=np.clip((yy-118)/34,0,1)[:,None]*255; m=Image.fromarray(a.astype('uint8'))
        f.paste(face,(0,0),m)
    if not on: f=Image.blend(f,face,.30)
    ImageDraw.Draw(f).text((w/2*S,176*S),NAMES[i],font=F0(40,700),fill=col,anchor='mm')
    im.paste(f,(0,0),rr(ww,hh,box,r))
    if on: ImageDraw.Draw(im).rounded_rectangle(box,radius=r,outline=(255,236,200),width=3*S)
    return im.resize((w,h),Image.LANCZOS)
def pic(i,on): return big(i,on) if i<2 else tile(i,on)
home=BG.copy()
