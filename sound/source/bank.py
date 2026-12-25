"""Makes the Wii's music file from score.py: records the single notes that the score needs, once, and packs them with the notes.
Usage: python3 bank.py <work directory> <out.agband> [intro: the opening's music, with the levels in the work directory's gains.json]
The instruments are those of MuseScore_General.sf3 (MIT, parts CC0 or public domain), played by fluidsynth."""
import sys,os,struct,subprocess,json,importlib,numpy as np
score=importlib.import_module(sys.argv[3] if __name__=='__main__' and len(sys.argv)>3 else 'score')
from concurrent.futures import ProcessPoolExecutor
from pack import enc
SR=32000; SF='/usr/share/sounds/sf3/MuseScore_General.sf3'
# recordings: program, bank, rate, darkest edge in Hz, release in ms, strengths, side of the stereo sample to use (None: both)
REC=dict(piano=(0,0,24000,5200,260,(48,92),0),guitar=(24,0,24000,5000,180,(56,),None),bass=(32,0,16000,1900,110,(78,),None),vibes=(11,0,24000,5400,420,(60,),None),
 flute=(73,0,24000,6000,130,(72,),None),clar=(71,0,24000,4500,130,(66,),None),strings=(48,0,22000,4600,330,(66,),0),sax=(65,0,24000,4300,110,(88,),None),drums=(40,128,32000,9000,90,(50,),None),
 trumpet=(56,0,24000,7500,90,(96,),None),brass=(61,0,22000,6000,120,(92,),None),kit=(32,128,24000,9500,200,(80,),None))
for _r,_c in getattr(score,'REC',{}).items(): REC[_r]=REC[_r][:2]+_c[:1]+REC[_r][3:5]+_c[1:]+REC[_r][6:]   # a small file may ask for less: rate, strengths
# players: recording, place, share of the room, width by pitch, vibrato
PLAY=dict(piano=('piano',-10,30,45,0),guitar=('guitar',34,24,10,0),bass=('bass',0,6,0,0),vibes=('vibes',-40,45,20,0),flute=('flute',18,42,0,1),clar=('clar',-26,40,0,0),strings=('strings',6,45,55,0),violins=('strings',-12,45,0,0),drums=('drums',10,16,0,0),
 pianoS=('piano',-4,30,45,0),saxS=('sax',4,38,0,1),alto=('sax',28,34,0,1),tpt=('trumpet',-14,34,0,1),brass=('brass',10,38,30,0),kit=('kit',8,18,0,0),drumS=('kit',0,26,0,0))
def record(a):                                                    # all notes of one instrument in a row, then cut apart
    d,rec,jobs=a; prog,bank,rate,edge,rel,_,side=REC[rec]; f=f'{d}/n_{rec}'; ch=9 if bank else 0; tag=json.dumps([jobs,REC[rec]])
    if os.path.exists(f+'.tag') and open(f+'.tag').read()==tag: q=np.load(f+'.npz'); return [q[str(i)] for i in range(len(jobs))]
    tr=b'\0\xff\x51\x03\x07\xa1\x20'+bytes([0,0xC0|ch,prog]); at=[]; now=0; wait=0
    for key,vel,sec in jobs: at.append(now+wait/1000); n=round((sec+.1)*1000); tr+=score_vlq(wait)+bytes([0x90|ch,key,vel])+score_vlq(n)+bytes([0x80|ch,key,0,0,0xB0|ch,120,0]); now+=(wait+n)/1000; wait=300
    tr+=score_vlq(500)+b'\xff\x2f\0'
    open(f+'.mid','wb').write(b'MThd'+struct.pack('>IHHH',6,0,1,500)+b'MTrk'+struct.pack('>I',len(tr))+tr)
    subprocess.run(['fluidsynth','-ni','-q','-R','0','-C','0','-g','1.0','-r','48000','-z','64','-T','wav','-F',f+'.wav',SF,f+'.mid'],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    raw=subprocess.run(['ffmpeg','-v','error','-i',f+'.wav','-f','f32le','-ac','2','-'],check=True,stdout=subprocess.PIPE).stdout; all_=np.frombuffer(raw,'<f4').reshape(-1,2).astype(float); all_=all_.mean(1) if side is None else all_[:,side]
    os.remove(f+'.wav'); out=[]
    for (key,vel,sec),t in zip(jobs,at):
        i=round(t*48000); m=round((sec+.4)*48000)//2*2; x=all_[i:i+m].copy(); x=np.pad(x,(0,m-len(x))); x[int((sec+.1)*48000):]=0; F=np.fft.rfftfreq(m,1/48000); X=np.fft.rfft(x)/np.sqrt(1+(F/edge)**4)*(F**2/(F**2+(30 if rec in('bass','drums','kit') else 85)**2))
        k=int(round(m*rate/48000)); y=np.fft.irfft(X[:k//2+1]*np.clip((rate/2-F[:k//2+1])/(rate*.04),0,1),k)*k/m; L=int(sec*rate)//2*2; y=y[:L]
        z=int(.03*rate); y[-z:]*=np.cos(np.linspace(0,np.pi/2,z))**2; out.append(y)
    np.savez(f+'.npz',**{str(i):y for i,y in enumerate(out)}); open(f+'.tag','w').write(tag); return out
def score_vlq(n):
    o=[n&127]; n>>=7
    while n: o.insert(0,n&127|128); n>>=7
    return bytes(o)
def pack_zone(a): x,_=a; return enc(x.tolist(),x[0].item(),20)
def build(d,out,gains):
    need={}                                                       # recording -> key -> strength layer -> longest use
    for lay,p,a,e,m,v,s,sc in score.ev:
        r=PLAY[p][0]; vs=REC[r][5]; vl=max([q for q in vs if v>=q-14] or [vs[0]]); need.setdefault(r,{}).setdefault((m,vl),0); need[r][m,vl]=max(need[r][m,vl],e-a)
    zones=[]; first={r:0 for r in REC}; used=[r for r in REC if r in need]; jobs={r:[] for r in used}
    for r in used:
        first[r]=len(zones); vs=REC[r][5]; rel=REC[r][4]/1000
        for vl in vs:
            ks=sorted(m for m,q in need[r] if q==vl); mid=[]
            step=1 if r in('drums','kit') else getattr(score,'STEP',3)
            while ks: c=ks[0]+(step//2); c=min(c,ks[-1]) if step>1 else c; cov=[k for k in ks if abs(k-c)<=step//2]; mid.append((c,cov)); ks=[k for k in ks if k not in cov]
            for c,cov in mid: sec=max(need[r][k,vl]*2**((k-c)/12) for k in cov)+rel*.75; jobs[r].append((c,vl,round(sec,3))); zones.append([r,c,min(cov),max(cov),0 if vl==vs[0] else vl-14,vl])
    with ProcessPoolExecutor(4) as ex: rec=[x for q in ex.map(record,[(d,r,jobs[r]) for r in used]) for x in q]
    top={r:max(np.abs(x).max() for x,z in zip(rec,zones) if z[0]==r) for r in used}
    pcm=[np.round(x/top[z[0]]*26000).astype(int) for x,z in zip(rec,zones)]
    with ProcessPoolExecutor(4) as ex: coded=list(ex.map(pack_zone,[(x,0) for x in pcm]))
    # a softer layer also covers the keys of the loud one and the other way round, wherever a key has only one
    layers=sorted({e[0] for e in score.ev}); LEN=score.LEN; notes={l:[] for l in layers}; names=list(PLAY); late=0
    for lay,p,a,e,m,v,s,sc in score.ev:
        t=round(a*SR); t+=LEN if t<0 else 0; t%=LEN; notes[lay].append((t,max(1,min(65535,round((e-a)*1000))),names.index(p),m,v,s|(2 if sc else 0)))
    ni,nz=len(names),len(zones); at=24+4*len(score.ROUNDS)+16*ni+32*nz+8*len(layers); data=b''; Z=b''; I=b''; Lx=b''; N=b''
    for l in layers: n=sorted(notes[l]); Lx+=struct.pack('>II',at+len(N),len(n)); N+=b''.join(struct.pack('>IHBBBBH',*q,0) for q in n)
    at+=len(N); sizes={}
    for z,(s,co,o,_),x in zip(zones,coded,pcm):
        rate=REC[z[0]][2]; Z+=struct.pack('>IIIBBBBhBB12x',at+len(data),len(co),round(rate*4096/SR),z[1],z[2],z[3],z[4],s[0],s[1],z[5]); b=np.array(co+[0]*(len(co)&1),dtype='uint8'); b=(b[0::2]<<4|b[1::2]).tobytes(); data+=b; sizes[z[0]]=sizes.get(z[0],0)+len(b)
    cnt={r:sum(z[0]==r for z in zones) for r in REC}
    for p in names: r,pan,send,wide,vib=PLAY[p]; I+=struct.pack('>BBHHbbbB6x',first[r],cnt[r],REC[r][4],int(min(65535,round(4096*gains.get(p,.3)))),pan,send,wide,vib)
    R=b''.join(struct.pack('>I',sum(1<<layers.index(l) for l in r)) for r in score.ROUNDS)
    open(out,'wb').write(b'AGB1'+struct.pack('>IIIII',LEN,len(score.ROUNDS),ni,nz,len(layers))+R+I+Z+Lx+N+data)
    return dict(total=at+len(data),notes=len(N),zones=nz,**sizes)
if __name__=='__main__':
    d,out=sys.argv[1:3]; os.makedirs(d,exist_ok=True); g=json.load(open(d+'/gains.json')) if os.path.exists(d+'/gains.json') else {}
    print(build(d,out,g))
