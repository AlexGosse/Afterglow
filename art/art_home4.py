# Home screen with a wide Games tile and one favorite. Usage: art_home4.py <art.py> <Outfit.ttf> <image dir> <header>
import re,os
s=open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'art_home3.py')).read().split('def big(i,on):')[0].replace("RECT[0]=(40,48,184,216)\n",""); exec(s)
big2=big
def star(i,on): # the favorite: a plain panel, its cover is drawn on top
    x,y,w,h=RECT[1]; im=BG.crop((x,y,x+w,y+h)).resize((w*S,h*S)).convert('RGB'); ww,hh=w*S,h*S; box=(M*S,M*S,ww-M*S,hh-M*S); r=20*S
    if on:
        g=rr(ww,hh,box,r).filter(ImageFilter.GaussianBlur(5*S)); im.paste(Image.new('RGB',(ww,hh),(255,170,90)),(0,0),g.point(lambda v:int(v*.75)))
    f=grad(ww,hh,(255,170,92),(222,66,96),.25) if on else grad(ww,hh,(92,54,108),(70,38,92),.25)
    ImageDraw.Draw(f).text((w/2*S,191*S),"Favorite",font=F0(16,650),fill=(255,246,232) if on else (226,206,226),anchor='mm')
    im.paste(f,(0,0),rr(ww,hh,box,r))
    if on: ImageDraw.Draw(im).rounded_rectangle(box,radius=r,outline=(255,236,200),width=3*S)
    return im.resize((w,h),Image.LANCZOS)
def pic(i,on): return big2(0,on) if i==0 else star(1,on) if i==1 else tile(i,on)
home=BG.copy()
for i in range(7): home.paste(pic(i,0),RECT[i][:2])
home.save(f'{out}/home_bg.png')
for i in range(7): pic(i,1).save(f'{out}/home_on{i}.png')
t=open(hdr).read().split('#define TILES')[0]
open(hdr,'w').write(t+'#define TILES 7\nstatic const short tileRect[TILES][4]={%s};\n'%','.join('{%d,%d,%d,%d}'%tuple(r) for r in RECT))
