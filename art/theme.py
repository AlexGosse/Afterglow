# Makes the "sunset" theme for WiiFlow Lite. Needs Pillow, NumPy and fontTools. Usage: theme.py <output folder>
import os,math,sys
from PIL import Image,ImageDraw,ImageFont,ImageFilter
import numpy as np
B=sys.argv[1]; T=B+'/wiiflow/themes_lite/sunset'; os.makedirs(T,exist_ok=True)
FONT=os.path.join(os.path.dirname(os.path.abspath(__file__)),'../power-on/Outfit.ttf')
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont
f=TTFont(FONT); instantiateVariableFont(f,{'wght':600},inplace=True); f.save(T+'/outfit.ttf')
CREAM=(255,244,226)
stops=[(0,(18,10,34)),(.45,(44,20,66)),(.8,(86,34,82)),(1,(120,50,80))]
def row(t):
    for (a,c),(b,d) in zip(stops,stops[1:]):
        if t<=b: k=(t-a)/(b-a); return [c[i]+(d[i]-c[i])*k for i in range(3)]
def bg(w,h,noise=.6):
    a=np.array([row(y/(h-1)) for y in range(h)])[:,None,:].repeat(w,1)
    a+=np.random.default_rng(1).uniform(-noise,noise,(h,w,1)); return Image.fromarray(a.clip(0,255).round().astype('uint8'))
b=bg(640,480)
glow=Image.new('L',(640,480),0); ImageDraw.Draw(glow).ellipse((60,250,580,560),fill=90)
glow=glow.filter(ImageFilter.GaussianBlur(70)); b.paste(Image.new('RGB',b.size,(240,100,90)),(0,0),glow.point(lambda v:int(v*.55)))
b.save(T+'/bg.png')
d=b.copy(); ImageDraw.Draw(d,'RGBA').rounded_rectangle((20,18,620,462),22,fill=(16,8,30,96)); d.save(T+'/bg_panel.png')
# recolour the stock symbols: keep their shape, change plate and colour
S=4
def icon(name,draw):
    for sel in (0,1):
        im=Image.new('RGBA',(48*S,48*S),(0,0,0,0)); dr=ImageDraw.Draw(im)
        dr.ellipse((2*S,2*S,46*S,46*S),fill=(255,138,92,255) if sel else (74,46,98,235))
        c=(36,16,46,255) if sel else (*CREAM,255); h=(255,138,92,255) if sel else (74,46,98,255)
        draw(dr,c,h); im.resize((48,48),Image.LANCZOS).save(f'{T}/{name}{"_s" if sel else ""}.png')
def P(*a): return [v*S for v in a]
def disc(d,c,h): d.ellipse(P(12,12,36,36),fill=c); d.ellipse(P(19,19,29,29),fill=h); d.ellipse(P(22,22,26,26),fill=c)
def cfg(d,c,h):
    for x,y in((16,28),(24,18),(32,25)): d.rounded_rectangle(P(x-1.3,12,x+1.3,36),S,fill=c); d.ellipse(P(x-4,y-4,x+4,y+4),fill=c)
def home(d,c,h): d.polygon(P(24,11,37,24,11,24),fill=c); d.rounded_rectangle(P(14.5,22,33.5,35),2*S,fill=c); d.rectangle(P(21.5,27,26.5,35),fill=h)
def cat(d,c,h):
    for x in(13,25.5):
        for y in(13,25.5): d.rounded_rectangle(P(x,y,x+9.5,y+9.5),2*S,fill=c)
def star(on):
    def f(d,c,h):
        pt=lambda R,r:[v*S for k in range(10) for v in(24+(R if k%2==0 else r)*math.sin(k*math.pi/5),25-(R if k%2==0 else r)*math.cos(k*math.pi/5))]
        d.polygon(pt(14,6),fill=c)
        if not on: d.polygon(pt(9,3.9),fill=h)
    return f
def grid(d,c,h):
    d.rounded_rectangle(P(11,16,37,33),6*S,fill=c); d.rectangle(P(15,23,22,25),fill=h); d.rectangle(P(17.5,20.5,19.5,27.5),fill=h); d.ellipse(P(27,20,30,23),fill=h); d.ellipse(P(31,25,34,28),fill=h)
for n,fn in dict(disc=disc,config=cfg,home=home,cats=cat,favon=star(1),favoff=star(0),games=grid).items(): icon(n,fn)
for n,sx in(('prev',1),('next',-1)):
    for sel in(0,1):
        im=Image.new('RGBA',(80*S,80*S),(0,0,0,0)); dr=ImageDraw.Draw(im); pts=[(48,18),(28,40),(48,62)]
        if sx<0: pts=[(80-x,y) for x,y in pts]
        dr.line([(x*S,y*S) for x,y in pts],fill=(255,138,92,255) if sel else (*CREAM,200),width=9*S,joint='curve')
        for x,y in(pts[0],pts[2]): dr.ellipse(P(x-4.5,y-4.5,x+4.5,y+4.5),fill=(255,138,92,255) if sel else (*CREAM,200))
        im.resize((80,80),Image.LANCZOS).save(f'{T}/{n}{"_s" if sel else ""}.png')
# buttons: 48 px high pill in three pieces
for sel in(0,1):
    im=Image.new('RGBA',(200*S,48*S),(0,0,0,0)); dr=ImageDraw.Draw(im)
    dr.rounded_rectangle(P(3,4,197,44),16*S,fill=(255,138,92,255) if sel else (84,52,108,240),outline=(255,236,200,255) if sel else (122,84,140,255),width=2*S)
    im=im.resize((200,48),Image.LANCZOS); s='_s' if sel else ''
    im.crop((0,0,48,48)).save(f'{T}/btn_l{s}.png'); im.crop((98,0,102,48)).save(f'{T}/btn_c{s}.png'); im.crop((152,0,200,48)).save(f'{T}/btn_r{s}.png')
# covers used while loading / when art is missing
fnt=lambda n:ImageFont.truetype(T+'/outfit.ttf',n)
for n,sz,t in(('loading_box',(512,340),'Loading'),('missing_box',(512,340),'No cover'),('loading_flat',(160,224),'Loading'),('missing_flat',(160,224),'No cover')):
    im=bg(*sz); dr=ImageDraw.Draw(im); x=sz[0]*.763 if 'box' in n else sz[0]/2
    dr.text((x,sz[1]/2),t,font=fnt(28 if 'box' in n else 24),fill=CREAM,anchor='mm'); im.save(f'{T}/{n}.png')
BGS="CONFIG CODE COVERBNR CFG_HB PARTCFG CFG_SRC BOOT CONFIGGC PLUGIN PATHS CHEAT EXPLORER GAMEINFO CHECKBOX HOME NANDEMU CATEGORY WBFS WAD DOWNLOAD ERROR SOURCE PROMPT GAME_SETTINGS ABOUT".split()
L=['[GENERAL]']
for k in('button','label','title','text'): L+=[f'{k}_font=outfit.ttf',f'{k}_font_color=#'+('FFF4E2FF' if k!='label' else 'F6DCE2FF')]
for a,b_ in(('left','l'),('center','c'),('right','r')): L+=[f'button_texture_{a}=btn_{b_}.png',f'button_texture_{a}_selected=btn_{b_}_s.png']
L+=['','[_COVERFLOW]','font=outfit.ttf','font_color=#FFF4E2FF','loading_cover_box=loading_box.png','missing_cover_box=missing_box.png','loading_cover_flat=loading_flat.png','missing_cover_flat=missing_flat.png','','[MAIN/BG]','texture=bg.png','','[GAME/BG]','texture=bg.png','']
for x in BGS: L+=[f'[{x}/BG]','texture=bg_panel.png','']
for sec,ic in(('CATEGORIES_BTN','cats'),('FAVORITES_ON','favon'),('FAVORITES_OFF','favoff'),('CONFIG_BTN','config'),('QUIT_BTN','home'),('DVD_BTN','disc'),('NEXT_BTN','next'),('PREV_BTN','prev'),('USB_BTN','games'),('DML_BTN','games'),('EMU_BTN','games'),('HOMEBREW_BTN','games'),('CHANNEL_BTN','games')):
    L+=[f'[MAIN/{sec}]',f'texture_normal={ic}.png',f'texture_selected={ic}_s.png','']
open(B+'/wiiflow/themes_lite/sunset.ini','w').write('\n'.join(L))
# preview sheet
pv=b.copy().convert('RGBA')
for n,x in(('cats',126),('favoff',194),('config',262),('home',330),('games',398),('disc_s',466)):
    i=Image.open(f'{T}/{n}.png'); pv.alpha_composite(i,(x,400))
for n,x in(('prev',20),('next_s',540)): pv.alpha_composite(Image.open(f'{T}/{n}.png'),(x,146))
pv.convert('RGB').save(B+'/theme-preview.png')
