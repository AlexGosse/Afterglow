# The Afterglow logo: a sun setting behind its own reflection, and the name in the same evening colors.
# Usage: art_logo.py <art.py> <Outfit.ttf> <image dir>   writes ui_logo.png (home screen) and wait_logo.png (loading screen)
import sys
src,font,out=sys.argv[1:4]; sys.argv=['art.py',font]
exec(open(src).read().split('E1=(255,190,150)')[0])
K=4; C=[(0,(255,216,128)),(.45,(255,146,96)),(1,(255,104,150))]
def ramp(t):
    t=np.clip(t,0,1)[...,None]; o=np.zeros(t.shape[:-1]+(3,))
    for (a,c),(b,d) in zip(C,C[1:]):
        k=np.clip((t-a)/(b-a),0,1); o=np.where(t>=a,np.array(c)*(1-k)+np.array(d)*k,o)
    return o
def fill(mask,w,h,t):
    a=np.dstack([ramp(t),np.asarray(mask.resize((w,h),Image.LANCZOS))]); return Image.fromarray(a.round().clip(0,255).astype('uint8'),'RGBA')
def word(d,x,y,size,anchor):
    f=ImageFont.truetype(font,round(size*K)); f.set_variation_by_axes([700]); d.text((x*K,y*K),"Afterglow",font=f,fill=255,anchor=anchor); return f.getlength("Afterglow")/K
def sun(d,cx,cy,r):
    d.ellipse(((cx-r)*K,(cy-r)*K,(cx+r)*K,(cy+r)*K),fill=255)
    for y0,y1 in ((.16,.32),(.52,.68)): d.rectangle((0,(cy+r*y0)*K,(cx+r+1)*K,(cy+r*y1)*K-1),fill=0)
def glow(im,k): # soft light behind it
    w,h=im.size; g=im.getchannel('A').filter(ImageFilter.GaussianBlur(5)).point(lambda v:int(v*k)); b=Image.new('RGBA',(w,h),(255,110,110,0)); b.putalpha(g); return Image.alpha_composite(b,im)
w,h=212,44; m=Image.new('L',(w*K,h*K)); d=ImageDraw.Draw(m); sun(d,22,22,13); L=word(d,43,22,25,'lm'); yy,xx=np.mgrid[0:h,0:w]
t=np.where(xx<40,(yy-9)/26,(xx-43)/L); glow(fill(m,w,h,t),.45).save(out+'/ui_logo.png')
w,h=240,40; m=Image.new('L',(w*K,h*K)); d=ImageDraw.Draw(m); L=word(d,120,20,29,'mm'); yy,xx=np.mgrid[0:h,0:w]
fill(m,w,h,(xx-120+L/2)/L).save(out+'/wait_logo.png')
l=Image.open(out+'/ui_logo.png'); b=Image.open(out+'/home_bg.png').convert('RGB'); b.paste(l,(42,7),l); b.save(out+'/home_bg.png') # part of the background; run art_home3.py first
import os; os.remove(out+'/ui_logo.png')
