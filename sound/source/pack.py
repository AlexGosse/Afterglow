"""Packs a wav as an .agsnd file for sound.c (4-bit IMA ADPCM), and writes back what the Wii will play.
Usage: python3 pack.py in.wav out.agsnd check.wav [loop]
File, big-endian: "AGS1", rate, frames (u32), channels, loop (u8), 2 zero bytes; for each channel: first value (s16), step index (u8), 0;
then the 4-bit samples, one byte per frame in stereo (left in the high half), two frames per byte in mono (first in the high half)."""
import sys,wave,struct,numpy as np
STEP=[7,8,9,10,11,12,13,14,16,17,19,21,23,25,28,31,34,37,41,45,50,55,60,66,73,80,88,97,107,118,130,143,157,173,190,209,230,253,279,307,337,371,408,449,494,544,598,658,724,796,876,963,1060,1166,1282,1411,1552,1707,1878,2066,2272,2499,2749,3024,3327,3660,4026,4428,4871,5358,5894,6484,7132,7845,8630,9493,10442,11487,12635,13899,15289,16818,18500,20350,22385,24623,27086,29794,32767]
IDX=[-1,-1,-1,-1,2,4,6,8]
def enc(x,p,i):
    p0,i0=p,i; codes=[]; out=[]
    for v in x:
        s=STEP[i]; d=v-p; c=0
        if d<0: c=8; d=-d
        q=s>>3
        if d>=s: c|=4; d-=s; q+=s
        if d>=s>>1: c|=2; d-=s>>1; q+=s>>1
        if d>=s>>2: c|=1; q+=s>>2
        p=max(-32768,min(32767,p-q if c&8 else p+q)); i=max(0,min(88,i+IDX[c&7])); codes.append(c); out.append(p)
    return (p0,i0),codes,out,(p,i)
if __name__=='__main__':
    w=wave.open(sys.argv[1]); ch=w.getnchannels(); n=w.getnframes(); rate=w.getframerate(); x=np.frombuffer(w.readframes(n),'<i2').reshape(-1,ch); loop=len(sys.argv)>4
    if ch==1 and n&1: x=x[:-1]; n-=1
    head=b''; cs=[]; out=[]
    for c in range(ch):
        v=x[:,c].tolist(); st=(v[0],0)
        if loop: st=enc(v[-8000:],v[-8000],20)[3]   # start as if the end had just played, so that the seam is silent
        s,co,o,end=enc(v,*st); head+=struct.pack('>hBB',s[0],s[1],0); cs.append(co); out.append(o)
    a=np.array(cs,dtype='uint8'); body=(a[0]<<4|a[1]) if ch==2 else (a[0][0::2]<<4|a[0][1::2])
    open(sys.argv[2],'wb').write(b'AGS1'+struct.pack('>IIBBH',rate,n,ch,loop,0)+head+body.tobytes())
    o=np.array(out).T; e=x-o; print(sys.argv[2],16+len(head)+len(body),'bytes, noise',round(10*np.log10((e.astype(float)**2).mean()/(x.astype(float)**2).mean()),1),'dB below the sound; seam step',(np.abs(o[0]-o[-1])).tolist() if loop else '')
    with wave.open(sys.argv[3],'wb') as w: w.setnchannels(ch); w.setsampwidth(2); w.setframerate(rate); w.writeframes(o.astype('<i2').tobytes())
