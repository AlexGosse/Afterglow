"""Afterglow's menu music and sound effects, written from scratch with numpy. No samples, nothing borrowed.
Usage: python3 synth.py <output directory>   -> music.wav (a seamless loop) and one wav per effect, 32 kHz."""
import sys,wave,numpy as np
SR=32000; BEAT=20000; BAR=4*BEAT; BARS=32; N=BARS*BAR   # 96 beats per minute, 80 seconds
rng=np.random.default_rng(1224)
hz=lambda m:440*2**((m-69)/12)
def tt(d): return np.arange(int(d*SR))/SR
def soft(x,a=.004,r=.03):   # no clicks at either end
    n,m=max(1,int(a*SR)),max(1,int(r*SR)); x=x.copy(); x[:n]*=np.sin(np.linspace(0,np.pi/2,n))**2; x[-m:]*=np.linspace(1,0,m)**2; return x
def tone(t,parts):          # parts: (ratio, level, decay per second)
    return lambda f:sum(l*np.exp(-d*t)*np.sin(2*np.pi*f*r*t) for r,l,d in parts if f*r<14000)
def plink(m,v=1,d=1.5):     # glassy, a bit wooden: between a kalimba and a bell
    t=tt(d); f=hz(m); k=(f/800)**.35
    x=tone(t,[(1,1,3.4*k),(2,.20,5*k),(3.01,.15,10*k),(5.43,.10,19*k),(8.2,.045,34*k)])(f)
    return soft(x*v,.0025,.1)
def bell(m,v=1,d=2.6):
    t=tt(d); f=hz(m); return soft(v*tone(t,[(1,.9,1.9),(1.003,.5,1.7),(2,.22,3),(4.01,.06,6)])(f),.008,.3)
def keys(m,v=1,d=1.2,hold=.5): # electric piano: a sine bent by another sine
    t=tt(d); f=hz(m); i=(.75*v+.15)*np.exp(-4*t); x=np.sin(2*np.pi*f*t+i*np.sin(2*np.pi*f*t))+.05*np.exp(-18*t)*np.sin(2*np.pi*min(f*9,13000)*t)
    return soft(v*x*np.exp(-1.6*t)*np.where(t<hold,1,np.exp(-9*(t-hold))),.004,.05)
def bass(m,v=1,d=1.):
    t=tt(d+.12); f=hz(m); x=np.sin(2*np.pi*f*t)+.32*np.exp(-3*t)*np.sin(4*np.pi*f*t)+.10*np.exp(-5*t)*np.sin(6*np.pi*f*t)
    return soft(v*x*np.exp(-1.1*t),.008,.12)
def pad(m,v,d,ph):          # warm and dark, breathes in and out
    t=tt(d); f=hz(m); x=0
    for k in range(1,9):
        if f*k<4000: x=x+np.sin(2*np.pi*f*k*(1+ph*.0011)*t+k*ph*1.7)/k**1.9*(1+.25*np.sin(2*np.pi*.17*t+ph+k))
    return soft(v*x,.9,1.3)
def lead(m,v,d):            # a soft whistle
    t=tt(d+.25); f=hz(m); vib=.0035*np.clip((t-.25)/.5,0,1)*np.sin(2*np.pi*5.1*t); p=2*np.pi*np.cumsum(f*(1+vib))/SR
    return soft(v*(np.sin(p)+.10*np.sin(2*p)+.035*np.sin(3*p)),.05,.28)
def noise(d,lo,hi,dec):
    n=int(d*SR); s=np.fft.rfft(rng.standard_normal(n)); f=np.fft.rfftfreq(n,1/SR); s*=np.exp(-((f-(lo+hi)/2)/((hi-lo)/2))**4); x=np.fft.irfft(s,n); x/=np.abs(x).max()
    return soft(x*np.exp(-dec*tt(d)),.006,.01)
def tok(v=1): t=tt(.12); return soft(v*np.exp(-45*t)*(np.sin(2*np.pi*1180*t)+.4*np.sin(2*np.pi*1770*t)),.002,.02)

class Loop:                 # everything wraps around, so the end runs into the start by itself
    def __init__(s): s.b=np.zeros((2,N))
    def add(s,x,beat,pan=0,g=1,human=.004):
        at=int(beat*BEAT+rng.normal(0,human)*SR)%N; i=(at+np.arange(len(x)))%N; a=(pan+1)*np.pi/4
        s.b[0][i]+=x*g*np.cos(a)*1.414; s.b[1][i]+=x*g*np.sin(a)*1.414
def around(x,ir): return np.fft.irfft(np.fft.rfft(x,N)*np.fft.rfft(ir,N),N)
def room(sec,dark):         # an evening-sized reverb
    t=tt(sec); o=[]
    for _ in range(2):
        s=np.fft.rfft(rng.standard_normal(len(t))); f=np.fft.rfftfreq(len(t),1/SR); s*=1/(1+(f/dark)**2)*(f/(f+180)); x=np.fft.irfft(s,len(t))*np.exp(-6.9*t/sec); x[:int(.018*SR)]=0; o.append(x/np.sqrt((x**2).sum()))
    return o

C={'F':([53,57,60,64,67],41),'Dm':([53,57,60,64],38),'Bb':([50,57,60,65],46),'Cs':([53,58,62,67],36),'Am':([52,55,60,64],45),
   'Gm':([53,57,58,62],43),'C13':([53,57,58,62],36),'Ab':([51,55,58,60],44),'Db':([53,56,60,63],37)}
A=['F','Dm','Bb','Cs','Am','Dm','Gm','C13']; B=['Bb','Am','Dm','Gm','Ab','Db','Cs','C13']; SONG=A+A+B+A
M1=[[(0,72),(.5,79),(1.5,81),(3,76)],[(1,77),(1.5,76),(2.5,72)],[(0,74),(.5,81),(1.5,82),(3,77)],[(1,79),(2,74),(2.5,77)],
    [(0,76),(.5,79),(1.5,84),(3,81)],[(1,77),(1.5,81),(2.5,76)],[(0,74),(.5,77),(1.5,82),(2.5,81)],[(0,79),(2,77),(3.5,79)]]
M2=[[(0,72),(.5,79),(1.5,81),(2.5,84),(3.5,79)],[(1,81),(1.5,77),(2.5,76)],[(0,74),(.5,81),(1.5,82),(2.5,86)],[(.5,84),(1.5,79),(3,77)],
    [(0,76),(.5,84),(1.5,88),(3,84)],[(1,81),(1.5,84),(2.5,81),(3.5,77)],[(0,82),(1,81),(1.5,77),(2.5,74)],[(0,79),(1.5,74),(2,77)]]
M4=[[(0,84),(.5,91),(2,88)],[(1.5,81)],[(0,82),(.5,89),(2,86)],[(2,79)],[(0,79),(.5,84),(1.5,88)],[(1,84),(2.5,81)],[(0,77),(1.5,82)],[(1,79)]]
L=[[(0,77,1.5),(1.5,81,1),(2.5,84,1.5)],[(0,79,3),(3,76,1)],[(0,77,1.5),(1.5,76,1),(2.5,81,1.5)],[(0,82,1),(1,81,1),(2,77,2)],
   [(0,79,1.5),(1.5,82,1),(2.5,84,1.5)],[(0,80,1.5),(1.5,77,1),(2.5,75,1.5)],[(0,74,3),(3,77,1)],[(0,79,2.5)]]
def music():
    pl,be,ke,ba,pa,le,pe=[Loop() for _ in range(7)]
    for bar,name in enumerate(SONG):
        ch,root=C[name]; part=bar//8; k=bar%8; at=bar*4
        for j,m in enumerate(ch):
            for ph,pan in ((1,-.6),(-1,.6)): pa.add(pad(m,.055 if j else .07,3.6,ph*(j+1)),at-.35,pan)
        hits=[(0,.55,.5),(1.5,.42,.3),(3,.36,.3)] if k%2==0 else [(.5,.40,.3),(2,.48,.5)]
        if part==3: hits=hits[:1]
        if part==0 and k<2: hits=hits[:1]
        for b,v,h in hits:
            for j,m in enumerate(ch): ke.add(keys(m+(12 if m<55 else 0),v*(1-.06*j),1.2,h),at+b+j*.012,-.25+.12*j,.17)
        if part==0 and k>=4 or part in(1,2):
            five=root+7 if root<41 else root-5
            for b,m,v,d in ([(0,root,1,.75),(1.5,root,.62,.3),(2,five,.8,.7),(3.5,root,.5,.25)] if part else [(0,root,.85,1.2),(2.5,five,.6,.6)]): ba.add(bass(m,v,d),at+b,0,.34)
        elif part==3 or k<4: ba.add(bass(root,.75,2),at,0,.30)
        for b,m in (M1[k] if part==0 else M2[k] if part==1 else M4[k] if part==3 else []): pl.add(plink(m,.8+.2*(b%1==0)),at+b,.30*np.sin(m*1.3),.30)
        if part==2:
            for b,m,d in L[k]: le.add(lead(m,1,d*.625),at+b,.08,.17)
            for q,b in enumerate((.5,1,2,2.5,3.5)): pl.add(plink(ch[(q*2+k)%len(ch)]+24,.5),at+b,(-1)**q*.5,.20)
        if part in(1,3) and k in(3,7): [be.add(bell(m,.6),at+2+q*.5,(-1)**q*.55,.13) for q,m in enumerate((86,89,91) if k==3 else (91,89,84))]
        if part==0 and k==7: be.add(bell(84,.6),at+3,.4,.13)
        if part in(1,2):
            for q in range(8): pe.add(noise(.07,5000,10500,55),at+q*.5+(.04 if q%2 else 0),.35,(.030,.013,.022,.015)[q%4])
        if part!=3 or k<4:
            pe.add(tok(),at+2.5,-.4,.040); 
            if part and k%2: pe.add(tok(.7),at+3.5,-.4,.040)
    dry=sum(g*x.b for g,x in ((1.25,pl),(1.35,be),(1.2,ke),(.8,ba),(.45,pa),(1,le),(2.6,pe)))
    # echoes for the plinks, three quarters of a beat apart, bouncing from side to side
    e=pl.b*.9+be.b+le.b*.5; echo=np.zeros_like(e); src=e
    for n in range(1,5): src=np.roll(src,int(.75*BEAT),1)[::-1]*.42; S=np.fft.rfft(src,axis=1); f=np.fft.rfftfreq(N,1/SR); src=np.fft.irfft(S/(1+(f/4500)**2),N,axis=1); echo+=src
    r=room(2.4,3200); send=pl.b*.5+be.b*.8+ke.b*.30+pa.b*.35+le.b*.55+pe.b*.25+echo*.5
    wet=np.stack([around(send[i],r[i]) for i in(0,1)])
    x=dry+echo+wet*.62
    S=np.fft.rfft(x,axis=1); f=np.fft.rfftfreq(N,1/SR); x=np.fft.irfft(S*(f**4/(f**4+35.**4))/(1+(f/11000)**6),N,axis=1)
    parts={n:np.sqrt((q.b**2).mean()) for n,q in zip(('plink','bell','keys','bass','pad','lead','perc'),(pl,be,ke,ba,pa,le,pe))}
    return x,parts

def seq(notes,total,wet=.22):   # short effects: notes as (start, sound), plus a small room
    n=int(total*SR); x=np.zeros(n)
    for s,y in notes: i=int(s*SR); y=y[:n-i]; x[i:i+len(y)]+=y
    ir=room(.5,4000)[0]; w=np.convolve(x,ir)[:n]; return soft(x+w*wet,.001,min(.12,total/3))
def effects():
    t=tt(.10); puff=soft(noise(.05,1500,5000,70),.002,.02)*.05
    return {
     'move':  (seq([(0,plink(84,.8,.13)*np.exp(-16*tt(.13))),(0,puff)],.16,.15),.30),
     'pick':  (seq([(0,plink(84,.8,.5)),(.075,plink(89,1,.6)),(.075,bell(101,.12,.6))],.62),.50),
     'back':  (seq([(0,plink(84,.8,.4)),(.08,plink(77,.9,.45))],.46),.42),
     'error': (seq([(0,keys(56,.9,.22,.10)),(.0,keys(62,.5,.22,.10)),(.15,keys(56,.9,.3,.14)),(.15,keys(62,.5,.3,.14))],.46,.12),.40),
     'wake':  (seq([(i*.07,bell(m,.55,1.)) for i,m in enumerate((72,79,84,91))],1.15,.35),.40),
     'start': (seq([(0,plink(77,.7,.8)),(.09,plink(81,.7,.8)),(.18,plink(84,.8,.9)),(.27,plink(91,1,1.1))]+[(.27,bell(m,.28,1.1)) for m in(65,72,76,79)],1.35,.35),.55)}
def save(p,x):
    x=np.atleast_2d(x); d=np.clip(np.round(x*32767),-32768,32767).astype('<i2').T.tobytes()
    with wave.open(p,'wb') as w: w.setnchannels(len(x)); w.setsampwidth(2); w.setframerate(SR); w.writeframes(d)
if __name__=='__main__':
    o=sys.argv[1]; x,parts=music(); print({k:round(20*np.log10(v+1e-9),1) for k,v in parts.items()}); g=.62/np.abs(x).max(); print('gain',g); save(o+'/music.wav',x*g)
    for n,(y,p) in effects().items(): save(f'{o}/{n}.wav',y/np.abs(y).max()*p); print(n,len(y)/SR)
