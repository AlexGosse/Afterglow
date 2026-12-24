from PIL import Image,ImageDraw,ImageFont
import sys
F=sys.argv[1] # Outfit at weight 600; art/theme.py makes one
o=open('font.h','w'); o.write('/* Outfit, SIL Open Font License */\ntypedef struct {unsigned short off_lo,off_hi; unsigned char w,h; signed char x,y; unsigned char adv;} Glyph;\n')
for n in(18,23,44):
    f=ImageFont.truetype(F,n); asc,_=f.getmetrics(); data=bytearray(); g=[]
    for c in range(32,127):
        b=f.getbbox(chr(c)); w,h=max(b[2]-b[0],0),max(b[3]-b[1],0); off=len(data)
        if w and h:
            im=Image.new('L',(w,h)); ImageDraw.Draw(im).text((-b[0],-b[1]),chr(c),font=f,fill=255); data+=im.tobytes()
        g.append('{%d,%d,%d,%d,%d,%d,%d}'%(off&65535,off>>16,w,h,b[0],b[1],round(f.getlength(chr(c)))))
    o.write('static const Glyph g%d[95]={%s};\nstatic const unsigned char a%d[]={%s};\n#define ASC%d %d\n'%(n,','.join(g),n,','.join(map(str,data)),n,asc))
