# Draws the home screen's pictures, see-through so that the moving waves show behind them.
# Usage: home_art.py <old art.py> <Outfit.ttf> <image dir> <home_art.h>
import sys,re
old,font,out,hdr=sys.argv[1:5]
sys.argv=['art.py',font]
src=open(old).read()
exec(src.split('E1=(255,190,150)')[0])
S=4; M=9
RECT=[(40,48,360,216),(412,62,176,188)]+[(40+i*112,264,112,124) for i in range(5)]
NAMES=["Games","","Play Disc","Wi-Fi","Homebrew","Updates","Wii Menu"]
F=lambda n,w=600:(lambda f:(f.set_variation_by_axes([w]),f)[1])(ImageFont.truetype(font,round(n*S)))
def a2(im,m): im=im.convert('RGBA'); im.putalpha(m); return im
def blurred(m,r): # wide blurs at a quarter of the size
    w,h=m.size; return m.resize((w//4,h//4),Image.BOX).filter(ImageFilter.GaussianBlur(r*S/4)).resize((w,h),Image.BICUBIC)
def scale(m,k): return m.point(lambda v:int(v*k))
def fade(w,h,a,b): return Image.fromarray(np.repeat(np.linspace(a,b,h)[:,None],w,1).round().astype('uint8'))
def edge(w,h,box,r,t): # only the outline, t pixels wide
    from PIL import ImageChops
    x,y,X,Y=box; i=round(t*S); return ImageChops.subtract(rr(w,h,box,r),rr(w,h,(x+i,y+i,X-i,Y-i),r-i))
def put(im,part,x=0,y=0): im.alpha_composite(part,(round(x),round(y)))
def symbol(d,i,cx,cy,c):
    s=S; C=0 # d draws on a mask: 0 cuts a hole
    if i==2: d.ellipse((cx-19*s,cy-19*s,cx+19*s,cy+19*s),fill=c); d.ellipse((cx-7*s,cy-7*s,cx+7*s,cy+7*s),fill=C); d.ellipse((cx-3*s,cy-3*s,cx+3*s,cy+3*s),fill=c)
    elif i==3:
        for r in (26,16.5): d.arc((cx-r*s,cy+13*s-r*s,cx+r*s,cy+13*s+r*s),225,315,fill=c,width=round(5*s))
        d.ellipse((cx-4.5*s,cy+6*s,cx+4.5*s,cy+15*s),fill=c)
    elif i==4:
        for x,y in ((-17,-17),(2,-17),(-17,2),(2,2)): d.rounded_rectangle((cx+x*s,cy+y*s,cx+(x+15)*s,cy+(y+15)*s),radius=4*s,fill=c)
    elif i==5:
        d.rounded_rectangle((cx-2.5*s,cy-19*s,cx+2.5*s,cy+3*s),radius=2.5*s,fill=c); d.polygon([(cx-11*s,cy-3*s),(cx+11*s,cy-3*s),(cx,cy+9*s)],fill=c)
        d.rounded_rectangle((cx-19*s,cy+13*s,cx+19*s,cy+18*s),radius=2*s,fill=c); d.rounded_rectangle((cx-19*s,cy+5*s,cx-14*s,cy+18*s),radius=2*s,fill=c); d.rounded_rectangle((cx+14*s,cy+5*s,cx+19*s,cy+18*s),radius=2*s,fill=c)
    elif i==6:
        d.polygon([(cx-21*s,cy+1*s),(cx,cy-19*s),(cx+21*s,cy+1*s)],fill=c); d.rounded_rectangle((cx-14*s,cy-4*s,cx+14*s,cy+18*s),radius=3*s,fill=c); d.rounded_rectangle((cx-4.5*s,cy+5*s,cx+4.5*s,cy+19*s),radius=2*s,fill=C)
def cases(f,w):
    for a,b,k,ang,cx,cy in [((64,156,190),(34,74,140),0,-13,w/2-74,84),((120,204,160),(40,120,128),2,13,w/2+74,84),((250,196,84),(226,112,60),1,0,w/2,80)]:
        c=CASE[k]=CASE.get(k) or case(a,b,k); c=c.resize((c.width*78*S//300,c.height*78*S//300),Image.LANCZOS).rotate(-ang,expand=True,resample=Image.BICUBIC)
        sh=Image.new('L',f.size); sh.paste(c.getchannel('A'),(round(cx*S-c.width/2),round((cy+5)*S-c.height/2))); put(f,a2(Image.new('RGB',f.size,(16,4,28)),scale(blurred(sh,6),.55)))
        put(f,c,cx*S-c.width/2,cy*S-c.height/2)
CASE={}
def pic(i,on):
    x,y,w,h=RECT[i]; W2,H2=w*S,h*S; im=Image.new('RGBA',(W2,H2)); big=i==0; r=(20 if big else 16)*S; box=(M*S,M*S,W2-M*S-1,H2-M*S-1); m=rr(W2,H2,box,r)
    if on: im=a2(Image.new('RGB',(W2,H2),(255,160,96)),scale(blurred(m,3.2),.85))
    else: im=a2(Image.new('RGB',(W2,H2),(10,2,24)),scale(blurred(m,3.5),.34))
    f=Image.new('RGBA',(W2,H2))
    if on: f=a2(grad(W2,H2,(255,134,88),(206,42,124),.4),m)
    else: # smoked glass: darker than the waves, a little light from above
        f=a2(Image.new('RGB',(W2,H2),(26,12,48)),scale(m,.56)); im.paste((0,0,0,0),(0,0),m); put(f,a2(Image.new('RGB',(W2,H2),(255,226,240)),Image.composite(fade(W2,H2,40,8),Image.new('L',(W2,H2)),m)))
    if on: put(f,a2(Image.new('RGB',(W2,H2),(255,240,220)),Image.composite(fade(W2,H2,52,0),Image.new('L',(W2,H2)),m)))
    if big:
        g=Image.new('RGBA',(W2,H2)); cases(g,w); f.alpha_composite(g if on else a2(g.convert('RGB'),scale(g.getchannel('A'),.9)))
        ink=Image.new('L',(W2,H2)); ImageDraw.Draw(ink).text((W2/2,180*S),NAMES[i],font=F(34,680),fill=255,anchor='mm')
    else:
        ink=Image.new('L',(W2,H2)); d=ImageDraw.Draw(ink); symbol(d,i,W2/2,48*S,255); d.text((W2/2,92*S),NAMES[i],font=F(16.5,640),fill=255,anchor='mm')
    put(f,a2(Image.new('RGB',(W2,H2),(60,4,40) if on else (8,0,20)),scale(blurred(ink,2),.45)),0,1.5*S)
    put(f,a2(Image.new('RGB',(W2,H2),(255,250,240) if on else (246,232,242)),ink))
    e=edge(W2,H2,box,r,2 if on else 1.2); put(f,a2(Image.new('RGB',(W2,H2),(255,240,212) if on else (255,214,236)),Image.composite(fade(W2,H2,255,170) if on else fade(W2,H2,120,34),Image.new('L',(W2,H2)),e)))
    im.alpha_composite(f)
    # premultiplied while shrinking, so that see-through pixels don't stain the edges
    a=np.asarray(im).astype(np.float32); a[...,:3]*=a[...,3:]/255; a=a.reshape(h,S,w,S,4).mean((1,3)); k=a[...,3:]; a[...,:3]=np.where(k>0,a[...,:3]*255/np.maximum(k,1e-3),0); return Image.fromarray(a.round().clip(0,255).astype('uint8'),'RGBA')
def saver(): # the logo in white, for the screen saver: it gets its color when drawn
    K=4; w,h=208,40; m=Image.new('L',(w*K,h*K)); d=ImageDraw.Draw(m); cx,cy,r=20,20,20
    d.ellipse(((cx-r)*K,(cy-r)*K,(cx+r)*K,(cy+r)*K),fill=255)
    for y0,y1 in ((.16,.32),(.52,.68)): d.rectangle((0,(cy+r*y0)*K,(cx+r+1)*K,(cy+r*y1)*K-1),fill=0)
    f=ImageFont.truetype(font,34*K); f.set_variation_by_axes([700]); d.text((49*K,20*K),"Afterglow",font=f,fill=255,anchor='lm'); print('saver ends at',49+f.getlength("Afterglow")/K,'of',w)
    return a2(Image.new('RGB',(w,h),(255,255,255)),m.resize((w,h),Image.BOX))
def logo(): # as in art_logo.py
    K=4; C=[(0,(255,216,128)),(.45,(255,146,96)),(1,(255,104,150))]; w,h=212,44; m=Image.new('L',(w*K,h*K)); d=ImageDraw.Draw(m)
    cx,cy,r=22,22,13; d.ellipse(((cx-r)*K,(cy-r)*K,(cx+r)*K,(cy+r)*K),fill=255)
    for y0,y1 in ((.16,.32),(.52,.68)): d.rectangle((0,(cy+r*y0)*K,(cx+r+1)*K,(cy+r*y1)*K-1),fill=0)
    f=ImageFont.truetype(font,25*K); f.set_variation_by_axes([700]); d.text((43*K,22*K),"Afterglow",font=f,fill=255,anchor='lm'); L=f.getlength("Afterglow")/K
    yy,xx=np.mgrid[0:h,0:w]; t=np.clip(np.where(xx<40,(yy-9)/26,(xx-43)/L),0,1); rgb=np.stack([np.interp(t,[c[0] for c in C],[c[1][k] for c in C]) for k in range(3)],-1)
    o=Image.fromarray(np.dstack([rgb,np.asarray(m.resize((w,h),Image.LANCZOS))]).round().astype('uint8'),'RGBA')
    g=a2(Image.new('RGB',(w,h),(255,110,110)),o.getchannel('A').filter(ImageFilter.GaussianBlur(5)).point(lambda v:int(v*.45))); g.alpha_composite(o); return g
if __name__=='__main__':
    saver().save(f'{out}/ui_saver.png')
    home=Image.new('RGBA',(640,480)); home.alpha_composite(logo(),(42,7))
    for i in range(7):
        if i!=1: home.alpha_composite(pic(i,0),RECT[i][:2]); pic(i,1).save(f'{out}/home_on{i}.png')
    home.save(f'{out}/home_bg.png')
    t=open(hdr).read().split('#define TILES')[0]
    open(hdr,'w').write(t+'#define TILES %d\nstatic const short tileRect[TILES][4]={%s};\n'%(len(RECT),','.join('{%d,%d,%d,%d}'%r for r in RECT)))
