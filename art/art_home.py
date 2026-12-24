# Draws the home screen, shelf pieces and font atlas for the menu. Usage: art_home.py <art.py> <Outfit.ttf> <image dir> <header>
import sys,os
src,font,out,hdr=sys.argv[1:5]
sys.argv=['art.py',font]
exec(open(src).read().split('E1=(255,190,150)')[0])
RECT=[(40,48,560,216)]+[(40+i*140,264,140,124) for i in range(4)]
NAMES=["Games","Play Disc","Wi-Fi","Homebrew","Wii Menu"]
old=icon
def icon(d,k,cx,cy,c,hole):
    s=S
    if k==1: old(d,91,cx,cy,c,hole)
    elif k==2: old(d,92,cx,cy,c,hole)
    elif k==3:
        for i,(x,y) in enumerate(((-17,-17),(2,-17),(-17,2),(2,2))): d.rounded_rectangle((cx+x*s,cy+y*s,cx+(x+15)*s,cy+(y+15)*s),radius=4*s,fill=c)
    else:
        d.polygon([(cx-21*s,cy+1*s),(cx,cy-19*s),(cx+21*s,cy+1*s)],fill=c); d.rounded_rectangle((cx-14*s,cy-4*s,cx+14*s,cy+18*s),radius=3*s,fill=c); d.rounded_rectangle((cx-4.5*s,cy+5*s,cx+4.5*s,cy+19*s),radius=2*s,fill=hole)
F0=F
def tile2(i,on):
    global RECT
    im=tile(i,on); return im
# the small tiles are narrower than before, so their label is a little smaller
import types
def F(n,w=600): return F0(16.5 if n==17.5 else n,w)
home=BG.copy()
for i in range(5): home.paste(tile(i,0),RECT[i][:2])
home.save(f'{out}/home_bg.png')
for i in range(5): tile(i,1).save(f'{out}/home_on{i}.png')
# shelf background: the same evening sky, calmer, with darker bars at the top and bottom
a=np.asarray(BG).astype(float); y=np.arange(H)[:,None,None]
k=np.where(y<62,.62,np.where(y>=412,.55,1.)); sh=Image.fromarray((a*k).clip(0,255).astype('uint8')); d=ImageDraw.Draw(sh)
d.line((0,62,W,62),fill=(92,58,104)); d.line((0,411,W,411),fill=(110,66,96)); sh.save(f'{out}/shelf_bg.png')
# soft glow and shadow, stretched as nine pieces: 64x64 with a 24 pixel border
def soft(col,r,blur,al,inset):
    m=Image.new('L',(256,256)); ImageDraw.Draw(m).rounded_rectangle((inset*4,inset*4,255-inset*4,255-inset*4),radius=r*4,fill=255); m=m.filter(ImageFilter.GaussianBlur(blur*4)).resize((64,64),Image.LANCZOS)
    im=Image.new('RGBA',(64,64),col+(0,)); im.putalpha(m.point(lambda v:int(v*al))); return im
soft((255,196,120),6,4,1,10).save(f'{out}/ui_glow.png'); soft((8,2,14),6,4,.75,10).save(f'{out}/ui_shadow.png')
m=Image.new('L',(256,256)); ImageDraw.Draw(m).rounded_rectangle((0,0,255,255),radius=124,fill=255); m=m.resize((64,64),Image.LANCZOS)
p=Image.new('RGBA',(64,64),(255,255,255,0)); p.putalpha(m); p.save(f'{out}/ui_pill.png')
# font atlas
CH=[chr(c) for c in range(32,127)]+['é','·']
SZ=[(16,560),(20,620),(31,700)]
at=Image.new('L',(512,512)); d=ImageDraw.Draw(at); x=y=1; rows=[]; heights=[]
for n,w in SZ:
    f=ImageFont.truetype(font,n); f.set_variation_by_axes([w]); asc,desc=f.getmetrics(); h=asc+desc; heights.append((h,asc)); g=[]
    for c in CH:
        wd=int(f.getlength(c)+.999); pad=1
        if x+wd+4>511: x=1; y+=h+2
        assert y+h<512,(n,c); d.text((x+pad,y),c,font=f,fill=255); g.append((x,y,wd+2,round(f.getlength(c)*64))); x+=wd+4
    rows.append(g); x=1; y+=h+2
f=Image.new('RGBA',at.size,(255,255,255,0)); f.putalpha(at); f.save(f'{out}/ui_font.png')
with open(hdr,'w') as o:
    o.write('/* made by art_home.py */\nstruct Glyph { short x, y, w, adv; };\n#define GLYPHS %d\nstatic const short fontH[3]={%s};\nstatic const Glyph glyphs[3][GLYPHS]={\n'%(len(CH),','.join(str(h) for h,_ in heights)))
    for g in rows: o.write('{'+','.join('{%d,%d,%d,%d}'%t for t in g)+'},\n')
    o.write('};\nstatic const short tileRect[5][4]={%s};\n'%','.join('{%d,%d,%d,%d}'%r for r in RECT))
print('atlas used',y)
