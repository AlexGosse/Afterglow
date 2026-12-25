import numpy as np,score,bank
from calibrate import play
for p,rd in (('flute',0),('clar',0),('violins',0),('bass',0),('saxS',2),('tpt',3),('alto',3),('pianoS',1)):
    y,_=play(rd,1,list(bank.PLAY).index(p),0); y=y.mean(0); bad=[];n=0
    L=score.ROUNDS[rd]; evs=[e for e in score.ev if e[1]==p and e[0] in L]
    for lay,_,a,e,m,v,sg,sc in evs:
        if e-a<.24: continue
        if any(o is not None and o[4]!=m and o[2]<e and o[3]+.05>a+.08 for o in evs): continue
        i=int((a+(.12 if e-a>.4 else .06))*32000); w=y[i:i+min(9600,int((e-a-.06)*32000))]; f0=440*2**((m-69)/12); S=abs(np.fft.rfft(w*np.hanning(len(w)),1<<17)); fr=np.arange(len(S))*32000/(1<<17)
        def comb(c): return sum(np.interp(f0*2**(c/1200)*h,fr,S)/h**.5 for h in(1,2,3))
        cs=np.arange(-150,151,3); c=cs[np.argmax([comb(c) for c in cs])]; n+=1
        if abs(c)>25: bad.append((round(a,1),m,int(c)))
    print(p,n,'notes measured, off by more than a quarter of a semitone:',bad[:6])
