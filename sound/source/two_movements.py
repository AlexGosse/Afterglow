"""Afterglow's menu music: "Lantern Hop" and, as a second movement, "Last Light", in one seamless loop. An original piece.
Played by fluidsynth with MuseScore_General (Debian package musescore-general-soundfont; MIT, parts CC0 or public domain),
one instrument at a time, then mixed here in a room of its own.
Usage: python3 two_movements.py <work directory> <out.wav>"""
import sys,os,struct,subprocess,wave,json,numpy as np
from concurrent.futures import ThreadPoolExecutor
SF='/usr/share/sounds/sf3/MuseScore_General.sf3'; SR=32000
rng=np.random.default_rng(7)
# ---- time: length of every beat in seconds, so that the music can slow down and breathe
I,II=.5625,.700; beats=[]
beats+=[I]*104                                                    # movement 1: two bars alone, tune, tune, middle (26 bars of 4)
beats+=[.575,.59,.61,.64,.67,.70,.74,.86]                         # the way into the waltz
wal=[1.03,1,1.0]*6+[1,1.02,1.05,1.05,1.08,1.14]; beats+=[II*x for x in [1.05,1.02,1]+wal[3:]+[1.02,1,1]+[.98]*15+[1,1.02,1.04,1.02,1.04,1.10]+[1.03,1,1]+[1]*15+[1.04,1.07,1.12]+[1.1,1.12,1.18]]
beats+=[.70,.67,.64,.61,.59,.575]                                 # and back
T0=np.concatenate([[0],np.cumsum(beats)]); LEN=round(T0[-1]*SR); TOT=len(beats)
def tm(b): n=int(np.floor(b)); q=n//TOT; n%=TOT; return q*T0[-1]+T0[n]+(b-np.floor(b))*beats[n]
# ---- instruments: program, bank, level in dB, place left to right, share of the room, darkest edge in Hz
INS=dict(piano=(0,0,-19.5,-.10,.30,5200),guitar=(24,0,-26,.34,.24,5000),bass=(32,0,-23,0,.06,1800),vibes=(11,0,-27.5,-.40,.45,5000),
 flute=(73,0,-22.5,.18,.42,6000),clar=(71,0,-26.5,-.26,.40,4500),strings=(48,0,-25,0,.45,4200),violins=(48,0,-21.5,-.12,.45,4800),drums=(40,128,-25,.10,.16,8500))
ev={k:[] for k in INS}
def note(ins,b,m,d,v,late=0.,loose=.007):                         # beat, pitch, length in beats, strength 0 to 1
    a=tm(b)+late+rng.normal(0,loose); e=max(a+.05,tm(b+d)+late); ev[ins].append((a,e,int(m),int(np.clip(v*127*(1+rng.normal(0,.045)),8,120))))
swell={k:[] for k in INS}
def sing(ins,b,m,d,v,late=.01,leg=1.04):                          # a held note that swells and lets go
    note(ins,b,m,d*leg,v,late); a,e=tm(b)+late,tm(b+d)+late
    for x in np.arange(0,1,.06): swell[ins].append((a+x*(e-a),int(78+34*np.sin(np.pi*min(1,x*1.15+.12))**.8)))
sw=lambda b:b+(.075 if abs(b%1-.5)<.01 else 0)
# ---- harmony: bass, voicing
H={'CM9':(36,[52,55,59,62]),'Am9':(33,[55,60,64]),'Dm7':(38,[53,57,60,62]),'F6':(29,[53,57,60]),'Dm9':(38,[53,57,60,64]),'G13':(31,[53,57,59,64]),'Gm9':(31,[53,57,58,62]),'C13':(36,[52,57,58,62]),'FM9':(41,[52,55,57,60]),
 'Bb13':(34,[50,55,56,60]),'Em7':(40,[50,55,59,62]),'Gs':(31,[53,57,60,64]),'C69':(36,[52,57,62]),'G/F':(29,[55,59,62,64]),'Fm':(41,[53,56,60,62]),'C/G':(31,[52,57,60,64]),
 'Fw':(29,[52,57,60]),'Am':(33,[55,60,64]),'BbM':(34,[50,57,60]),'Cs':(36,[53,58,62]),'Dm':(38,[53,57,60]),'Gm':(31,[53,58,62]),'C7':(36,[52,58,62]),'Ab':(32,[55,58,60]),'Db':(37,[53,56,60]),'Dw':(38,[53,57,64])}
A=[['CM9'],['Am9'],['Dm9'],['G13'],['CM9'],['Gm9','C13'],['FM9','Bb13'],['Em7','Gs']]
A_=A[:6]+[['Dm7','G13'],['C69']]
B=[['FM9'],['G/F'],['Em7'],['Am9'],['Dm7'],['Fm'],['C/G'],['Gs','G13']]
M1=[['CM9'],['Dm9','Gs']]+A+A_+B
# the hook (bar 1), its answer (bar 2), then longer lines that leave room
hookA=[(0,67,.45),(.5,69,.8),(1.5,64,.45),(2,67,1.7)]; hookB=[(0,72,.45),(.5,74,.8),(1.5,69,.45),(2,72,1.7)]
tA=[hookA,hookB,[(0,69,.45),(.5,72,.9),(1.5,76,.45),(2,74,.95),(3,72,.45),(3.5,69,.5)],[(0,71,1.4),(1.5,67,2)],
    hookA,hookB[:3]+[(2,72,.95),(3,69,.9)],[(.5,69,.45),(1,72,.45),(1.5,76,.5),(2,74,1.4),(3.5,72,.5)],[(0,71,.95),(1,67,2.2)]]
tA_=[[(0,67,.45),(.5,69,.8),(1.5,64,.45),(2,67,.95),(3,69,.45),(3.5,71,.5)],hookB,tA[2],[(0,71,.95),(1,74,.45),(1.5,67,2)],
     hookA,[(0,72,.45),(.5,74,.8),(1.5,69,.45),(2,72,.95),(3,74,.45),(3.5,76,.5)],[(0,77,.95),(1,76,.45),(1.5,72,.5),(2,74,1.4),(3.5,71,.5)],[(0,72,2.8)]]
tB=[[(0,69,1.4),(1.5,72,2.4)],[(0,71,1.4),(1.5,74,2.4)],[(0,76,.95),(1,74,.45),(1.5,71,2.4)],[(0,72,.95),(1,71,.45),(1.5,69,2.2)],
    [(0,69,.95),(1,72,.45),(1.5,77,2.4)],[(0,74,.95),(1,72,.45),(1.5,68,2.4)],[(0,67,.45),(.5,69,.9),(1.5,72,.45),(2,76,1.9)],[(0,74,1.9),(2,71,1.8)]]
W1=['Fw','Am','BbM','Cs','Dm','Am','Gm','C7']; W2=['BbM','Am','Gm','Fw','Ab','Db','Cs','C7']; W3=['Fw','Am','BbM','Cs','Dm','Am','Gm','F6']
wA=[[(0,69,2),(2,72,1)],[(0,76,2),(2,74,1)],[(0,74,1.5),(1.5,72,.5),(2,69,1)],[(0,67,2.7)],[(0,65,2),(2,69,1)],[(0,72,2),(2,69,1)],[(0,70,1.5),(1.5,69,.5),(2,65,1)],[(0,67,2.7)]]
wB=[[(0,74,2),(2,77,1)],[(0,76,2),(2,72,1)],[(0,74,1.5),(1.5,72,.5),(2,70,1)],[(0,69,2.8)],[(0,72,2),(2,75,1)],[(0,77,2),(2,75,1)],[(0,74,1),(1,72,1),(2,70,1)],[(0,67,2.8)]]
wA_=wA[:6]+[[(0,70,1),(1,69,1),(2,67,1)],[(0,65,2.8)]]
arch=lambda k,n:.90+.16*np.sin(np.pi*(k+.6)/n)                    # every phrase leans toward its middle
rubs=[]
def check(b,m,d,ch):
    if d>=.9 and any((m-c)%12==1 for c in H[ch][1]+[H[ch][0]]): rubs.append((b,m,ch))
def low(m): return m if m>=28 else m+12
def next_root(k): return H[M1[k+1][0]][0] if k+1<len(M1) else 36
# ---- movement 1
for k,bar in enumerate(M1):
    at=4*k; sec='i' if k<2 else 'A' if k<10 else 'a' if k<18 else 'B'; ph=(k-2)%8 if k>1 else k; ar=arch(ph%4,4)
    pick=[(0,.50,1.3),(1.5,.40,.45),(3,.44,.8)] if k%2==0 else [(.5,.40,.9),(2,.48,1.2),(3.5,.38,.45)]
    if sec=='B': pick=[(0,.44,1.9),(2,.38,1.7)]
    if k==17: pick=[(0,.46,2.5)]
    for b,v,d in pick:                                            # guitar: fingers, not a strum machine
        ch=H[bar[-1] if b>=2 or(b>=1.9) else bar[0]][1]
        if b==3.5 and k+1<len(M1): ch=H[M1[k+1][0]][1]            # leans into the next bar
        for j,m in enumerate(ch): note('guitar',at+sw(b),m,d,v*(1.06 if j==len(ch)-1 else .9),.006*j+(.012*j if sec=='B' else 0))
    if k>0:                                                       # bass: walks a little toward the next chord
        r0=H[bar[0]][0]; r1=H[bar[-1]][0]; nr=next_root(k); five=r0+7 if r0+7<=43 else r0-5; near=nr+(1 if rng.random()<.35 else -1) if abs(nr-r1)>1 else nr+7 if nr+7<44 else nr-5
        if k in(1,): line=[(2,r1,1.3,.60),(3.5,near,.45,.48)]
        elif sec=='B': line=[(0,r0,1.8,.62),(2,r1 if len(bar)>1 else five,1.4,.52),(3.5,near,.45,.42)]
        elif k==17: line=[(0,36,2.6,.62),(3,43,.9,.45)]
        elif len(bar)>1: line=[(0,r0,1.35,.66),(1.5,five,.42,.46),(2,r1,1.35,.62),(3.5,near,.42,.48)]
        else: line=[(0,r0,1.35,.66),(1.5,r0,.40,.44),(2,five,1.35,.58),(3.5,near,.42,.48)]
        for b,m,d,v in line: note('bass',at+sw(b),low(m),d,v,-.004)
    for b in range(8):                                            # brushes
        if sec!='i' or k==1: note('drums',at+sw(b*.5),42,.2,(.30,.16,.24,.18,.28,.15,.25,.20)[b]*(.8 if sec=='B' else 1),.004,.005)
    if sec in 'Aa' or sec=='B':
        note('drums',at+1,40,.4,.24*ar,.012); note('drums',at+3,40,.4,.27*ar,.012); note('drums',at,36,.4,.30); 
        if k%2: note('drums',at+sw(2.5),36,.4,.22)
    if sec=='i': continue
    tune=(tA if sec=='A' else tA_ if sec=='a' else tB)[ph]
    for b,m,d in tune:
        check(at+b,m,d,bar[-1] if b>=2 else bar[0]); v=ar*(1 if b in(0,2) else .92)
        if sec=='A': note('piano',at+sw(b),m,d*1.05,.50*v,.012); note('vibes',at+sw(b),m,d*1.2,.34*v,.016)
        elif sec=='a': sing('flute',at+sw(b),m,d,.60*v,.0); note('piano',at+sw(b),m-12 if m>71 else m,d,.40*v,.014)
        else: sing('violins',at+sw(b),m,d,.62*v,-.03,1.06); note('piano',at+sw(b),m,d,.36*v,.015)
    # inner voices: the third or seventh of each chord, handed on by the smallest step
    if sec in 'aB' or(sec=='A' and ph>3):
        for q,c in enumerate(bar): d=4/len(bar); vo=H[c][1]; sing('strings' if sec!='a' else 'clar',at+q*d,vo[1] if sec!='a' else vo[2],d*.97,.44,-.04 if sec!='a' else .01)
        if sec!='a':
            for q,c in enumerate(bar): d=4/len(bar); sing('strings',at+q*d,H[c][1][0],d*.97,.42,-.04); sing('strings',at+q*d,H[c][1][2]+(0 if sec=='A' else 0),d*.97,.38,-.04)
    if (sec,ph) in(('A',3),('a',3),('a',7),('B',3)):              # answers in the gaps
        for b,m,v in {('A',3):[(2.5,76,.34),(3,74,.30)],('a',3):[(2.5,76,.36),(3,79,.32),(3.5,76,.28)],('a',7):[(1.5,76,.34),(2,79,.34),(2.5,81,.36)],('B',3):[(2.5,76,.32),(3,79,.30)]}[sec,ph]: note('vibes',at+sw(b),m,1.6,v)
    if sec=='B':                                                  # piano ripples under the strings
        vo=H[bar[0]][1]
        for b,j in ((.5,0),(1,1),(2,2),(2.5,3),(3,2),(3.5,1)): note('piano',at+b,vo[j%len(vo)],.9,.25,.0,.01)
# ---- the way into the waltz: the hook once more, alone and slower, then its answer over a chord that wants to go to F
at=104
for b,m,d,v in [(0,67,.5,.46),(.5,69,1,.44),(1.5,64,.5,.38),(2,67,1.8,.42),(4,72,.5,.44),(4.5,74,1,.42),(5.5,69,.6,.36),(6,72,2,.38)]: note('piano',at+b,m,d*1.1,v,.01)
for b,ch,d in [(0,[36,52,59],3.8),(4,[34,53,58,62],3.8)]:
    for j,m in enumerate(ch): note('piano',at+b,m,d,.32,.02*j)
for m,m2 in ((52,53),(59,58),(62,62)): sing('strings',at,m,3.9,.42,-.05); sing('strings',at+4,m2,3.9,.40,-.05)
note('bass',at,36,3.5,.5); note('bass',at+4,36,3.6,.46); note('vibes',at+3,79,2,.26); note('vibes',at+7,77,2,.24)
# ---- movement 2
at0=112
for k,(c,tune) in enumerate(zip(W1+W2+W3,wA+wB+wA_)):
    at=at0+3*k; part=k//8; ph=k%8; ar=arch(ph,8); root,vo=H[c]
    for b,m,d in tune:
        check(at+b,m,d,c); v=ar*(1 if b==0 else .9)
        if part==0: note('piano',at+b,m,d*1.03,.52*v,.012,.009)
        elif part==1: sing('violins',at+b,m,d,.68*v,-.04,1.06); note('piano',at+b,m,d,.36*v,.012); (k>=12) and sing('flute',at+b,m,d,.44*v,0)
        else:
            if ph<6: sing('clar',at+b,m,d,.62*v,0); sing('violins',at+b,m+12,d,.36*v,-.04,1.05)
            note('piano',at+b,m,d,(.42 if ph<6 else .50)*v,.012)
    # left hand: one low note, two soft chords that are never quite the same
    note('piano',at,low(root)+(12 if root<31 else 0),2.6,.36*ar,-.006)
    for b in (1,2):
        for j,m in enumerate(vo[:3]):
            if part!=1 or b==1: note('piano',at+b,m,.95,(.27 if b==1 else .22)*ar,.008*j,.009)
    if part or ph>=4:
        for j,m in enumerate(vo): sing('strings',at,m-(12 if part==1 and j==0 and m>54 else 0),2.95,(.46 if part==1 else .38)*ar,-.05,1.02)
    if part==1 or(part==2 and ph<7): note('bass',at,low(root),2.2,.56*ar); (ph%2) and note('bass',at+2,low(root)+(7 if low(root)<37 else -5),.9,.42)
    if part==1:                                                   # guitar broken chords, light brushes
        for q,j in enumerate((0,1,2,1,2,1)): note('guitar',at+q*.5,vo[j%len(vo)]+(12 if j==2 else 0),1.2,.34-.02*(q%2),0,.01)
    if part and ph<7: note('drums',at+1,40,.3,.17,.01); note('drums',at+2,40,.3,.20,.01)
    if (part,ph) in((0,3),(2,3)): note('vibes',at+1.5,74,1.6,.30); note('vibes',at+2,77,1.8,.30)
# ---- and back: the rhythm of the hook returns before its notes do
at=at0+72
for m in H['Dw'][1]: sing('strings',at,m,2.95,.36,-.05)
for m in (53,57,59): sing('strings',at+3,m,2.9,.34,-.05)
note('piano',at,38,2.8,.34); note('piano',at,57,2.5,.26); note('piano',at+3,43,2.6,.34)
for b,m,v in [(.5,65,.30),(1,69,.34),(2,64,.30),(3,62,.32),(3.5,64,.36),(4.5,59,.32),(5,62,.34)]: note('piano',at+b,m,1.2,v,.01)
for b,v in ((3.5,.34),(4.5,.36),(5.5,.38)):
    for j,m in enumerate(H['G13'][1]): note('guitar',at+b,m,.6,v,.007*j)
note('bass',at+3,31,1.6,.5); note('bass',at+5,35,.9,.46)
for q in range(4): note('drums',at+4+q*.5,42,.2,.14+.03*q)
# ---- play: the last eight seconds, then the whole piece, which is kept: so the end already rings into the start
def vlq(n):
    o=[n&127]; n>>=7
    while n: o.insert(0,n&127|128); n>>=7
    return bytes(o)
def play(ins,d):
    prog,bank,*_=INS[ins]; ch=9 if bank==128 else 0; L=LEN/SR; PRE=8; E=[]
    for q in(-1,0,1):
        for a,e,m,v in ev[ins]:
            
            if a+q*L+PRE>=0: E+=[(a+q*L+PRE,2,bytes([0x90|ch,m,v])),(e+q*L+PRE,0,bytes([0x80|ch,m,0]))]
        for a,v in swell[ins]:
            if a+q*L+PRE>=0: E.append((a+q*L+PRE,1,bytes([0xB0|ch,11,v])))
    E=[x for x in E if x[0]<L+PRE+.5]; E.sort(key=lambda x:(x[0],x[1])); tr=b'\0\xff\x51\x03\x07\xa1\x20'+bytes([0,0xC0|ch,prog]); t=0
    for a,_,b in E: n=round(a*1000); tr+=vlq(max(0,n-t))+b; t=max(t,n)
    tr+=vlq(500)+b'\xff\x2f\0'; f=f'{d}/{ins}'; new=b'MThd'+struct.pack('>IHHH',6,0,1,500)+b'MTrk'+struct.pack('>I',len(tr))+tr
    if os.path.exists(f+'.npy') and open(f+'.mid','rb').read()==new: return np.load(f+'.npy')
    open(f+'.mid','wb').write(new)
    subprocess.run(['fluidsynth','-ni','-q','-R','0','-C','0','-g','0.7','-r','48000','-O','s16','-T','wav','-F',f+'_48.wav',SF,f+'.mid'],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    raw=subprocess.run(['ffmpeg','-v','error','-i',f+'_48.wav','-af','aresample=32000:filter_size=64','-f','f32le','-ac','2','-'],check=True,stdout=subprocess.PIPE).stdout; os.remove(f+'_48.wav')
    x=np.frombuffer(raw,'<f4').reshape(-1,2).T; x=x[:,PRE*SR:PRE*SR+LEN]; x=np.pad(x,((0,0),(0,LEN-x.shape[1]))); np.save(f+'.npy',x); return x
def room():                                                       # a small wooden hall: a few early echoes, then a warm tail
    n=int(1.9*SR); t=np.arange(n)/SR; o=[]
    for side in(0,1):
        s=np.fft.rfft(rng.standard_normal(n)); f=np.fft.rfftfreq(n,1/SR); a=np.fft.irfft(s*(f/(f+160))/(1+(f/2600)**2),n)*np.exp(-6.9*t/1.9); b=np.fft.irfft(s*(f/(f+400))/(1+(f/6500)**2),n)*np.exp(-6.9*t/.7)
        y=(a/np.sqrt((a**2).sum())+.6*b/np.sqrt((b**2).sum()))*(1-np.exp(-t/.02)); y[:int(.02*SR)]=0
        for ms,g in ((11,.30),(17,.22),(23,.20),(31,.15),(41,.12)): y[int((ms+side*2.3)*SR/1000)]+=g*(-1)**(ms%2)
        o.append(y/np.sqrt((y**2).sum()))
    return o
if __name__=='__main__':
    d,out=sys.argv[1:3]; os.makedirs(d,exist_ok=True); print('length',LEN/SR,'s',LEN,'bytes')
    with ThreadPoolExecutor(4) as ex: st=dict(zip(INS,ex.map(lambda i:play(i,d),INS)))
    N=LEN; f=np.fft.rfftfreq(N,1/SR); dry=np.zeros((2,N)); wet=np.zeros((2,N)); rm=[np.fft.rfft(np.pad(y,(0,N-len(y)))) for y in room()]; lev={}
    for i,(p,b,db,pan,send,edge) in INS.items():
        x=st[i]; bl=(x**2).mean(0)[:N//3200*3200].reshape(-1,3200).mean(1); act=bl>bl.max()*1e-3; g=10**(db/20)/np.sqrt(bl[act].mean())
        x=np.fft.irfft(np.fft.rfft(x*g,axis=1)/np.sqrt(1+(f/edge)**4)*(f**2/(f**2+(30 if i=='bass' else 90)**2)),N,axis=1)
        mono=x.mean(0); wide=.55 if i in('strings','violins','piano') else .25; side=(x[0]-x[1])/2*wide; a=(pan+1)*np.pi/4; y=np.stack([mono*np.cos(a)*1.414+side,mono*np.sin(a)*1.414-side])
        lev[i]=y; dry+=y; wet+=y*send
    w=np.stack([np.fft.irfft(np.fft.rfft(wet[c])*rm[c],N) for c in(0,1)]); x=dry+w*1.0
    # a gentle hand on the level: loud places give way by up to about 3 dB
    k=int(.25*SR); e=np.convolve(np.pad((x**2).mean(0),k,mode='wrap'),np.hanning(2*k+1)/k,'valid'); g=(1+e/(10**(-17/10)))**-.22; x=x*g
    x*=10**(-20/20)/np.sqrt((x**2).mean()); pk=np.abs(x).max(); print('peak',pk.round(2)); x*=min(1,.9/pk)
    json.dump([rubs],open(d+'/rubs.json','w')); print('rubs',rubs)
    marks=[('intro',0,8),('A',8,40),('A2',40,72),('B',72,104),('into',104,112),('W1',112,136),('W2',136,160),('W3',160,184),('back',184,190)]
    print('%8s'%''+''.join('%8s'%m[0] for m in marks)+'   dB');
    for n,y in list(lev.items())+[('ALL',x)]: print('%8s'%n+''.join('%8.1f'%(10*np.log10((y[:,int(tm(a)*SR):int(tm(b)*SR) if b<190 else N]**2).mean()+1e-9)) for _,a,b in marks))
    o=np.clip(np.round(x*32767),-32768,32767).astype('<i2').T.tobytes(); w=wave.open(out,'wb'); w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes(o); w.close()
