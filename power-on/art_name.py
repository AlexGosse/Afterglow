# The name under the loading circle, the same picture the menu uses, on black. Usage: art_name.py <wait_logo.png>
import sys
from PIL import Image
import numpy as np
l=Image.open(sys.argv[1]).convert('RGBA'); k=Image.new('RGB',l.size); k.paste(l,(0,0),l); assert l.size==(240,40)
a=np.asarray(k).astype(float); r,g,b=a[...,0],a[...,1],a[...,2]
y=16+(65.738*r+129.057*g+25.064*b)/256; u=128+(-37.945*r-74.494*g+112.439*b)/256; v=128+(112.439*r-94.154*g-18.285*b)/256
o=np.empty((40,480)); o[:,0::2]=y; o[:,1::4]=(u[:,0::2]+u[:,1::2])/2; o[:,3::4]=(v[:,0::2]+v[:,1::2])/2
open('art_name.yuv','wb').write(o.round().clip(0,255).astype('uint8').tobytes())
open('art_name.S','w').write('.section .rodata\n.balign 32\n.globl art_name\nart_name: .incbin "art_name.yuv"\n')
open('art_name.h','w').write('extern const unsigned char art_name[];\nstatic const struct rect name = {200,276,240,40};\n')
