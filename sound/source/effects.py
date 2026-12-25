"""The six menu sounds, played on the same instruments as the music. All notes fit both movements.
Usage: python3 effects.py <work directory> <output directory>"""
import sys,os,struct,subprocess,numpy as np,synth,two_movements as t
from concurrent.futures import ThreadPoolExecutor
SR=32000; G,V,P=24,11,0      # guitar, vibraphone, piano
# name: length, peak, darkest edge in Hz, notes (start, instrument, pitch, length, strength 0 to 127)
FX=dict(move=(.16,.26,4500,[(0,G,72,.10,62)]),
 pick=(.62,.44,5500,[(0,G,72,.4,72),(.075,G,79,.5,84),(.075,V,79,.5,54)]),
 back=(.48,.38,4500,[(0,G,79,.3,66),(.085,G,72,.4,72)]),
 error=(.42,.36,2600,[(0,P,48,.10,64),(0,P,54,.10,50),(.14,P,48,.16,60),(.14,P,54,.16,46)]),
 wake=(1.3,.36,5500,[(i*.085,V,m,1.1,48+5*i) for i,m in enumerate((67,72,74,79))]+[(0,P,55,1.1,40)]),
 start=(1.45,.50,6000,[(i*.095,G,m,1.2,70+5*i) for i,m in enumerate((60,67,74,79))]+[(.285,V,m,1.2,50) for m in(72,79,84)]+[(.285,P,48,1.2,60),(.285,P,55,1.2,52)]))
def make(n):
    sec,peak,edge,notes=FX[n]; E=[]; ch={G:0,V:1,P:2}; L=int(sec*SR)
    for a,i,m,d,v in notes: E+=[(a+.1,1,bytes([0x90|ch[i],m,v])),(a+.1+d,0,bytes([0x80|ch[i],m,0]))]
    E.sort(); tr=b'\0\xff\x51\x03\x07\xa1\x20'+b''.join(bytes([0,0xC0|c,i]) for i,c in ch.items()); now=0
    for a,_,b in E: x=round(a*1000); tr+=t.vlq(x-now)+b; now=x
    tr+=t.vlq(900)+b'\xff\x2f\0'; f=f'{sys.argv[1]}/fx_{n}'
    open(f+'.mid','wb').write(b'MThd'+struct.pack('>IHHH',6,0,1,500)+b'MTrk'+struct.pack('>I',len(tr))+tr)
    subprocess.run(['fluidsynth','-ni','-q','-R','0','-C','0','-g','0.9','-r','48000','-T','wav','-F',f+'.wav',t.SF,f+'.mid'],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    x=np.frombuffer(subprocess.run(['ffmpeg','-v','error','-i',f+'.wav','-ar','32000','-ac','1','-f','f32le','-'],check=True,stdout=subprocess.PIPE).stdout,'<f4').astype(float); os.remove(f+'.wav')
    on=np.argmax(np.abs(x)>np.abs(x).max()*.02); x=np.pad(x[max(0,on-32):],(0,L))[:L]       # answers the button at once
    F=np.fft.rfftfreq(L,1/SR); x=np.fft.irfft(np.fft.rfft(x)/np.sqrt(1+(F/edge)**4)*(F**2/(F**2+90**2)),L)
    rng=np.random.default_rng(3); k=int(.45*SR); tt=np.arange(k)/SR; ir=np.convolve(rng.standard_normal(k),np.hanning(9)/4.5,'same')*np.exp(-15*tt); ir[:300]=0; ir/=np.sqrt((ir**2).sum())
    x=synth.soft(x+.16*np.convolve(x,ir)[:L],.0008,min(.25,sec*.45)); synth.save(f'{sys.argv[2]}/{n}.wav',x/np.abs(x).max()*peak)
    return n,sec,'peak after',int(np.argmax(np.abs(x))/32),'ms'
if __name__=='__main__':
    with ThreadPoolExecutor(4) as ex:
        for r in ex.map(make,FX): print(*r)
