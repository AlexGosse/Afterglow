"""The score of Afterglow's menu music: "Lantern Hop" and, as a second movement, "Last Light". An original piece.
Four rounds: the tune, then a piano solo, a saxophone solo, and a hidden one: big band bebop at twice, then three times the speed, and a drum solo. Every note goes into a layer;
ROUNDS says which layers play in which round, so whatever stays the same is stored once. bank.py turns it into the Wii's file."""
import re,numpy as np
SR=32000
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
ev=[]; LAYER='band'; SING=0   # layer, instrument, start, end, pitch, strength, swells or not, scoop
def note(ins,b,m,d,v,late=0.,loose=.007):                         # beat, pitch, length in beats, strength 0 to 1
    a=tm(b)+late+rng.normal(0,loose); e=max(a+.05,tm(b+d)+late); ev.append((LAYER,ins,a,e,int(m),int(np.clip(v*127*(1+rng.normal(0,.045)),8,120)),SING,''))
def sing(ins,b,m,d,v,late=.01,leg=1.04):                          # a held note that swells and lets go
    global SING; SING=1; note(ins,b,m,d*leg,v,late); SING=0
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
        LAYER='two' if sec=='a' else 'band'
        for b,m,d,v in line: note('bass',at+sw(b),low(m),d,v,-.004)
    LAYER='band'
    for b in range(8):                                            # brushes
        if sec!='i' or k==1: note('drums',at+sw(b*.5),42,.2,(.30,.16,.24,.18,.28,.15,.25,.20)[b]*(.8 if sec=='B' else 1),.004,.005)
    if sec in 'Aa' or sec=='B':
        note('drums',at+1,40,.4,.24*ar,.012); note('drums',at+3,40,.4,.27*ar,.012); note('drums',at,36,.4,.30); 
        if k%2: note('drums',at+sw(2.5),36,.4,.22)
    if sec=='i': continue
    tune=(tA if sec=='A' else tA_ if sec=='a' else tB)[ph]
    LAYER='head' if k<24 else 'band'                              # the last two bars of the tune are in every round
    for b,m,d in tune:
        check(at+b,m,d,bar[-1] if b>=2 else bar[0]); v=ar*(1 if b in(0,2) else .92)
        if sec=='A': note('piano',at+sw(b),m,d*1.05,.50*v,.012); note('vibes',at+sw(b),m,d*1.2,.34*v,.016)
        elif sec=='a': sing('flute',at+sw(b),m,d,.60*v,.0); note('piano',at+sw(b),m-12 if m>71 else m,d,.40*v,.014)
        else: sing('violins',at+sw(b),m,d,.62*v,-.03,1.06); note('piano',at+sw(b),m,d,.36*v,.015)
    LAYER='band'
    # inner voices: the third or seventh of each chord, handed on by the smallest step
    if sec in 'aB' or(sec=='A' and ph>3):
        for q,c in enumerate(bar): d=4/len(bar); vo=H[c][1]; sing('strings' if sec!='a' else 'clar',at+q*d,vo[1] if sec!='a' else vo[2],d*.97,.44,-.04 if sec!='a' else .01)
        if sec!='a':
            for q,c in enumerate(bar): d=4/len(bar); sing('strings',at+q*d,H[c][1][0],d*.97,.42,-.04); sing('strings',at+q*d,H[c][1][2]+(0 if sec=='A' else 0),d*.97,.38,-.04)
    LAYER='head'
    if (sec,ph) in(('A',3),('a',3),('a',7),('B',3)):              # answers in the gaps
        for b,m,v in {('A',3):[(2.5,76,.34),(3,74,.30)],('a',3):[(2.5,76,.36),(3,79,.32),(3.5,76,.28)],('a',7):[(1.5,76,.34),(2,79,.34),(2.5,81,.36)],('B',3):[(2.5,76,.32),(3,79,.30)]}[sec,ph]: note('vibes',at+sw(b),m,1.6,v)
    if sec=='B':                                                  # piano ripples under the strings
        vo=H[bar[0]][1]
        for b,j in ((.5,0),(1,1),(2,2),(2.5,3),(3,2),(3.5,1)): note('piano',at+b,vo[j%len(vo)],.9,.25,.0,.01)
    LAYER='band'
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

# ---- the solos: 22 bars, over the same chords; then the tune takes over again
# note + length (w h q e s = whole to sixteenth, t = triplet, x = sextuplet, z = thirty-second; . = half as long again), ! accent, ~ scoop from below, + two at once, r rest
KEY=dict(C=0,D=2,E=4,F=5,G=7,A=9,B=11); DUR=dict(w=4,h=2,q=1,e=.5,s=.25,t=1/3,x=1/6,z=1/8)
SOLO=dict(piano="""
G4e A4e re E4e G4q re D5e | E5q! D5e C5e A4e C5e re G4e | A4t C5t E5t G5e F5e E5e C5e D5e A4e | B4e D5e F5e E5e rq Bb4e B4e |
G5q! E5e G5e A5e G5e E5e D5e | F5e D5e Bb4e A4e G4e Bb4e D5e E5e | C6q! A5e G5e E5e D5e C5e Ab4e | G4e B4e D5e G5e rq A5s G5s E5s D5s |
C5s D5s E5s G5s A5s! G5s E5s D5s C5s A4s G4s E4s G4s A4s C5s D5s | E5e! re G5s E5s D5s C5s A4q re E5e | F5s E5s D5s C5s A4s C5s D5s F5s A5s! G5s F5s E5s D5s C5s A4s F4s | G4s B4s D5s F5s Ab5s! G5s F5s D5s B4s Ab4s G4s F4s E4e re |
E5t G5t C6t E6q! D6t C6t A5t G5q | Bb5s! A5s G5s F5s D5s F5s G5s A5s Bb5e G5e E5e C5e | A5s! F5s D5s A4s C5s D5s F5s A5s B5e! A5e F5e D5e | C5+C6q! G4+G5e A4+A5e C5+C6e D5+D6e E5+E6q! |
A5+C6+E6e! G5+D6e E5+A5+C6q! C5+A5e E5+C6e rq | G5+B5+D6e! F5+C6e D5+G5+B5q! D5+G5e G5+B5e rq | B5t! G5t E5t B5t! G5t E5t D5t E5t G5t B5q! | C6s! B5s A5s G5s E5s D5s C5s A4s C5s D5s E5s G5s A5q! |
A5e F5e D5+D6e! C6e A5e F5e E5e D5e | Ab5+C6q.! Ab5e F5e D5e C5e Ab4e""",
sax="""
re G4e~ C5q. B4e A4e G4e | E4h~ rq G4e A4e | C5e~ D5e F5q. E5e D5e C5e | B4q. A4e re F4e G4e A4e |
E5q!~ E5e D5e C5e D5e E5e G5e | F5q. D5e Bb4e D5e C5e A4e | A4e C5e E5q~ D5e C5e Ab4e F4e | G4q. B4e D5q~ rq |
re G4s A4s C5t! D5t E5t G5t! E5t D5t C5s D5s E5s G5s | A5q!~ G5t E5t D5t C5t! D5t E5t G5t! A5t G5t | F5x! E5x D5x C5x A4x C5x D5x! F5x A5x G5x F5x D5x C5x! A4x C5x D5x F5x A5x C6q!~ | B5t! G5t F5t Ab5t! F5t D5t B4x! D5x F5x Ab5x G5x F5x D5s B4s G4s B4s |
C5x! D5x E5x G5x E5x D5x C5x! E5x G5x A5x G5x E5x D5x! E5x G5x B5x A5x G5x E5e! G5e | Bb5t! A5t G5t F5t! D5t Bb4t E5x! G5x Bb5x A5x G5x E5x C5x! D5x E5x G5x A5x Bb5x | A5x! F5x D5x A5x! F5x D5x A5x! F5x C5x A5x! F5x C5x Ab5x! F5x D5x Ab5x! F5x D5x Ab5x! F5x B4x Ab5x! F5x B4x | C6q!~ B5x! A5x G5x E5x D5x C5x A4x! C5x D5x E5x G5x A5x C6e! re |
A5q!~ C6t! A5t F5t E5t! G5t A5t C6t! B5t A5t | B5x! G5x D5x B5x! G5x D5x B5x! G5x E5x B5x! G5x E5x D5z! E5z G5z A5z B5z! A5z G5z E5z D5x! B4x D5x E5x G5x A5x | B5t! G5t E5t G5t! E5t B4t D5x! E5x G5x B5x A5x G5x E5x! G5x B5x D6x B5x G5x | C6q!~ A5x! G5x E5x D5x C5x A4x C5x! D5x E5x G5x A5x C6x D6e! C6e |
F5z! A5z C6z A5z F5z! D5z F5z A5z C6x! A5x F5x D5x F5x A5x C6t! D6t C6t A5t! F5t D5t | Ab5q!~ C6t! Ab5t F5t D5t! C5t Ab4t C5q~""")
def pitch(x): return KEY[x[0]]+12*(int(x[-1])+1)+x.count('b')-2*x.count('b')+x.count('#')
clash=[]
def solo(ins,text,base,late,leg):
    bars=[b.split() for b in text.replace('\n',' ').split('|')]; assert len(bars)==22,len(bars)
    for k,bar in enumerate(bars):
        b=0; heat=.86+.20*min(1,k/14)                              # starts easy, gets hotter
        for i,t in enumerate(bar):
            t0=t; acc,sc=('!' in t),('~' in t); t=t.strip('!~').replace('!','').replace('~',''); dot=t[-1]=='.'; t=t.rstrip('.'); d=DUR[t[-1]]*(1.5 if dot else 1); body=t[:-1]
            if body!='r':
                ps=[pitch(p) for p in body.split('+')]; at=8+4*k+b; short=d<=.25 or abs(d-1/3)<.01; up=max(ps)
                v=base*heat*(1.17 if acc else .97 if abs(b%1)<.01 else .88)*(1+.004*(up-74)); length=d*(leg if d<1 else .93)
                ch=H[M1[2+k][-1] if b>=1.99 else M1[2+k][0]]; pcs={c%12 for c in ch[1]+[ch[0]]}
                if d>=.9 and any((ps[-1]-c)%12==1 for c in pcs) and ps[-1]%12 not in pcs: clash.append((ins,k+1,t0,M1[2+k]))
                for j,m in enumerate(ps):
                    LAYERS(ins); note(ins+'S',at+(.075 if abs(d-.5)<.01 and abs(b%1-.5)<.01 else 0),m,length,min(.93,v*(1 if m==up else .8)),late+rng.normal(0,.003)+.004*j,.004)
                    ev[-1]=ev[-1][:6]+(1 if ins=='sax' else 0,'~' if sc else '')
            b+=d
        assert abs(b-4)<1e-6,(ins,k+1,b)
def LAYERS(n):
    global LAYER; LAYER='solo_'+n
solo('piano',SOLO['piano'],.70,.004,.92); solo('sax',SOLO['sax'],.74,.012,.98)
# ---- the band under the solos: the bass walks through the second eight, brushes and kick get livelier, the piano or guitar jabs
LAYER='walk'
for k,line in zip(range(10,18),([36,40,43,44],[45,43,40,39],[38,41,45,44],[43,41,38,37],[36,38,40,42],[43,41,36,37],[38,41,43,35],[36,43,36,40])):
    for b,m in enumerate(line): note('bass',4*k+b,m,.92,(.68 if b%2==0 else .62),-.004)
    if k%4==3: note('bass',4*k+3.66,line[3]-1,.25,.42)
ev+=[('walk3',)+e[1:] for e in ev if e[0]=='walk' and e[2]<tm(56)-.03]
LAYER='walk3'
for k,line in zip(range(14,18),([36,40,43,45,43,40,38,42],[43,46,50,46,36,40,43,37],[38,41,45,41,43,47,50,37],[36,40,43,45,48,45,43,40])):
    for b,m in enumerate(line): note('bass',4*k+b/2,min(m,48),.44,.72 if b%2==0 else .64,-.004,.004)
LAYER='drive'
for k in range(12,24):
    a=4*k; h=1.0+.02*(k-12)
    for q in range(8):
        note('kit',a+q*.5,51,.5,(.44 if q%2 else .38)*h,0,.003)
        if q%2: note('kit',a+q*.5+.33,51,.5,.30*h,0,.003); note('kit',a+q*.5,44,.2,.34,0,.003)
    for b in ((1.33,2.83),(.83,3.33),(1.83,2.33),(.33,3.67))[k%4]: note('kit',a+b,38,.2,.36*h,0,.003)
    note('kit',a+(2.83 if k%2 else 1.5),36,.3,.50*h,0,.003)
    if k in(15,17,19,23): [note('kit',a+3+q/6,(38,38,48,48,45,43)[q],.3,.40+.04*q,0,.003) for q in range(6)]
    if k in(14,18): note('kit',a,49,1.6,.58,0,.003)
LAYER='lift'
for k in range(2,24):
    a=4*k; hot=k>=10
    for b,v in (((.5,.18),(1.5,.20),(2.5,.18),(3.5,.24)) if hot else((1.5,.16),(3.5,.20))): note('drums',a+sw(b),42,.2,v,.004)
    if hot: note('drums',a+1.66,40,.3,.15,.01); note('drums',a+3.66,40,.3,.18,.01); note('drums',a+2,36,.4,.24)
    if k in(9,17): [note('drums',a+3+q/3,40,.3,.24+.07*q) for q in range(3)]
LAYER='jabs'                                                      # for the saxophone; the solo piano has its own hands full
for k in range(4,24):
    for b in (((0,1.5),(1,2.5),(.5,3.5),(1.5,3))[k%4] if k<18 else (0,)):
        ch=H[M1[k][-1] if b>=2 else M1[k][0]][1]
        for j,m in enumerate(ch[1:] if k<18 else ch): note('piano',4*k+sw(b),m+(12 if m<53 else 0),.35 if k<18 else 1.6,.27+.05*(k>=10),.005*j)
LAYER='left'                                                      # the solo piano's left hand
for k in range(4,24):
    for b,d in (((1.5,.4),),((.5,.3),(3,.5)),((2.5,.4),),((1,.3),(3.5,.4)))[k%4] if k<18 else ((0,3.2),):
        ch=H[M1[k][-1] if b>=2 else M1[k][0]][1]
        for j,m in enumerate(ch[:3]): note('piano',4*k+sw(b),m,d,.30,.004*j)
# ---- the hidden round: the whole band jumps to twice the speed, 22 bars become 44, over chords that race through three keys
Q=dict(C=[0,4,7,11],Am=[9,0,4,7],D7=[2,6,9,0],Dm=[2,5,9,0],G7=[7,11,2,5],Em=[4,7,11,2],A7=[9,1,4,7],Gm=[7,10,2,5],C7=[0,4,7,10],F=[5,9,0,4],Bb7=[10,2,5,8],Eb7=[3,7,10,1],Ab=[8,0,3,7],B7=[11,3,6,9],E=[4,8,11,3],Fm=[5,8,0,3],D9=[2,6,0,4])
CH="C C|Am D7|Dm G7|Em A7|Dm G7|Gm C7|F Bb7|Em A7 Dm G7|C Eb7 Ab B7|E G7 C C|Dm Eb7 Ab B7|E G7 C C|C Eb7 Ab B7|E G7 Gm C7|F F Fm Bb7|Em A7 Dm G7|F F|G7 G7|Em A7|Am D9|G7 G7|G7 G7"
FAST=[b.split() for b in CH.split('|')]
tpt="""G4s A4s C5s E5s G5q!~ rs E5s G5s A5s C6q!~ | C6s! B5s A5s G5s E5s C5s D5s E5s F#5s A5s C6s! B5s A5s F#5s E5s D5s |
F5s A5s C6s E6s! D6x! C6x A5x F5x A5x C6x D6x! C6x Ab5x F5x D5x B4x D5s F5s Ab5s B5s | G5x! B5x D6x E6x D6x B5x G5t! F#5t E5t C#5x! E5x G5x Bb5x A5x G5x C#6e! re |
D5x! F5x A5x C6x A5x F5x E6t! D6t C6t Ab5x! F5x D5x B4x D5x F5x Ab5t! B5t D6t | F6q!~ D6x! Bb5x A5x G5x F5x D5x E5x! G5x Bb5x Db6x C6x Bb5x G5t! E5t C5t |
A5x C6x E6x! C6x A5x C6x E6x! C6x A5x G5x F5x E5x D5x F5x Ab5x C6x! Bb5x Ab5x F5t! Ab5t C6t | B5x! G5x E5x D6x! B5x G5x C#6x! A5x G5x E5x G5x A5x C6x! A5x F5x D5x F5x A5x B5x D6x F6x! D6x B5x G5x |
E6q!~ rh. | rw | D5x! F5x A5x C6x! A5x F5x Eb5x! G5x Bb5x Db6x! Bb5x G5x C6x! Ab5x Eb5x C5x! Eb5x Ab5x B5x! F#5x D#5x B4x! D#5x A5x | G#5x! B5x E6x B5x G#5x E5x F5x! G5x B5x D6x B5x G5x E6x! C6x G5x E6x! C6x G5x G6q!~ |
rh Ab5x! C6x Eb6x! C6x Ab5x Eb5x D#6x! B5x A5x F#5x D#5x B4x | rh G5x! Bb5x D6x F6x! D6x Bb5x E6x! C6x Bb5x G5x E5x C5x | C6x! A5x F5x E6x! C6x A5x C6x! A5x F5x E6x! C6x A5x C6x! Ab5x F5x Eb6x! C6x Ab5x D6x! Bb5x Ab5x F6x! D6x Bb5x | E6x! D6x B5x G5x B5x D6x C#6x! A5x G5x E5x G5x A5x D6x! C6x A5x F5x A5x C6x B5t! D6t F6t! |
C6t! A5t C6t E6t! C6t E6t A5t! C6t E6t G6q!~ | F6t! D6t B5t D6t! B5t G5t A5t! B5t D6t F6q!~ | E6e! re rh. | D6e! re rh. |
rh. D5z F5z G5z B5z D6z F6z G6z F6z! | G6q!~ rh."""
alto="""rw | rw | rw | rw | rw | rw | rw | rh. rs G4s A4s B4s |
C5x! D5x E5x G5x! E5x D5x Eb5x! F5x G5x Bb5x! G5x Eb5x Ab5x! G5x Eb5x C5x! Eb5x G5x F#5x! D#5x B4x A4x! B4x D#5x | G#5x! E5x B4x G#4x! B4x E5x F5x! D5x B4x G4x! B4x D5x E5x! G5x C6x! G5x E5x C5x G5q!~ | rw | rw |
C5x! E5x G5x B5x! G5x E5x Bb4x! Db5x Eb5x G5x! Eb5x Db5x rh | E5x! G#5x B5x G#5x! E5x B4x D5x! F5x G5x B5x! G5x F5x rh | """
alto+=' | '.join(re.sub(r'(\d)',lambda m:str(int(m[0])-1),b) for b in tpt.split('|')[14:])   # from here on together, an octave apart
def lines(ins,text):
    LAYERS('epic'); bars=[b.split() for b in text.replace('\n',' ').split('|')]; assert len(bars)==22,(ins,len(bars)); last=0
    for k,bar in enumerate(bars):
        b=0
        for t0 in bar:
            acc,sc='!' in t0,'~' in t0; t=t0.replace('!','').replace('~',''); dot=t[-1]=='.'; t=t.rstrip('.'); d=DUR[t[-1]]*(1.5 if dot else 1)
            if t[:-1]!='r':
                x=b%.5; push=.035 if abs(x-.25)<.01 and d==.25 else 0; m=pitch(t[:-1]); at=8+4*k+b+push; heat=.70+.16*min(1,k/12)
                if d>=1:
                    q=len(FAST[k]); ch=Q[FAST[k][min(q-1,int(b*q/4+.01))]]
                    if m%12 not in ch and any((m-c)%12==1 for c in ch): clash.append((ins,k+1,t0))
                note(ins,at,m,d*(.98 if d<1 else .92),min(.95,heat*(1.16 if acc else .92)),0,.004); ev[-1]=ev[-1][:6]+(1 if d>=1 else 0,'~' if sc else '')
            b+=d
        assert abs(b-4)<1e-6,(ins,k+1,b)
lines('tpt',tpt); lines('alto',alto)
LAYER='epic'; line=36
def nearest(pc,ref,lo=29,hi=50): return min((m for m in range(lo,hi) if m%12==pc%12),key=lambda m:(abs(m-ref),m))
flat=[(8+4*k+4/len(b)*q,4/len(b),c) for k,b in enumerate(FAST) for q,c in enumerate(b)]
for i,(at,d,c) in enumerate(flat):                                # eight steps of bass to the bar
    if at<12 or at>=80: continue
    ch=Q[c]; st=1/3 if at>=8+4*12-.01 else .5; n=round(d/st); nx=nearest(Q[flat[i+1][2]][0],line) if i+1<len(flat) else 31; root=nearest(ch[0],line); up=1 if root<39 else -1
    steps=[root,nearest(ch[1],root+3*up),nearest(ch[2],root+7*up)][:max(1,n-1)]; 
    if n==2: steps=[root]
    if n==3: steps=[root,nearest(ch[1 if i%2 else 2],root+5*up)]
    if n>4: steps=[root,nearest(ch[1],root+3*up),nearest(ch[2],root+7*up),nearest(ch[3],root+10*up),nearest(ch[2],root+7*up)][:n-1]
    steps.append(nx+(1 if steps[-1]>nx else -1))
    for q,m in enumerate(steps): note('bass',at+q*st,m,st*.9,.74 if q%2==0 else .68,-.004,.004)
    line=steps[-1]
def voicing(c): ch=Q[c]; return [nearest(ch[1],56,50,70),nearest(ch[3],61,50,72),nearest(ch[0]+2 if c!='E' else ch[2],65,55,75)]
for k in range(1,18):                                             # piano: short, off the beat, never the same twice
    for b in ((.75,2),(0,1.25,2.75),(.5,1.75,3.25),(.25,2.25,3.5))[k%4] if k<12 else ((1/3,4/3,7/3,3),(2/3,2,10/3))[k%2] if k<16 else ((0,1,2,3)):
        q=len(FAST[k]); c=FAST[k][min(q-1,int(b*q/4+.01))]
        for j,m in enumerate(voicing(c)): note('piano',8+4*k+b+(.03 if b%.5 else 0),m,.22,.50 if k<16 else .62,.003*j,.004)
for k in [4,6,7,8,9,10,11,12,13,14,15]+list(range(16,22)):                                            # the brass answers in the shout chorus
    for b,d in {16:((0,.3),(1,.3),(2,.3),(3,.9)),17:((0,.3),(1,.3),(2,.3),(3,.9)),18:((0,.35),),19:((0,.35),),20:(),21:((0,1.2),),4:((0,.25),(1.5,.3)),6:((.5,.25),(2,.3)),7:((3,.25),(3.5,.25)),8:((0,.3),(2,.25),(3,.25)),9:((1.5,.25),(3,.3)),10:((0,.25),(1,.25),(2.5,.3)),11:((2,.25),(3,.3)),12:((0,.3),(2,.3)),13:((0,.3),(2,.3)),14:((0,.25),(2/3,.25),(2,.3)),15:((1,.25),(2,.25),(3,.3))}[k]:
        q=len(FAST[k]); c=FAST[k][min(q-1,int(b*q/4+.01))]
        for m in [nearest(Q[c][0],48,43,55)]+[x+(12 if x<60 else 0) for x in voicing(c)]: note('brass',8+4*k+b,m,d,.72 if k>15 else .60,.002)
K=lambda b,m,v,d=.5: note('kit',b,m,d,v,.0,.003)
for k in range(1,18):
    a=8+4*k
    if k<12:
        for q in range(8):                                        # ride: ding, ding-a, ding, ding-a
            K(a+q*.5,51,.58 if q%2 else .50); q%2 and K(a+q*.5+.33,51,.40); q%2 and K(a+q*.5,44,.42,.2); K(a+q*.5,36,.20,.2)
        for b,v in ((.33,.36),(1.83,.46),(2.75,.34)) if k%3==0 else ((1.33,.44),(2.5,.36),(3.83,.50)) if k%3==1 else ((.75,.40),(2.33,.38),(3.33,.46)): K(a+b,38,v*(.9+.15*(k>8)),.2)
        if k%2: K(a+2.83,36,.62,.3)
        if k>7: [K(a+(1 if k%2 else 3)+q/6,38,.30+.05*q,.15) for q in range(6)]
    else:                                                         # three to the beat now, and the snare will not sit still
        for q in range(12): K(a+q/3,51,.60 if q%3==0 else .50); q%2 and K(a+q/3,44,.42,.2); q%2 and K(a+q/3+.21,51,.36)
        for q in range(12):
            if (q*5+k*3)%7<3: K(a+q/3,38,.34+.02*(k-12)+(.18 if (q+k)%4==0 else 0),.2)
        for b in (0,1,2,3) if k>=16 else (4/3,3) if k%2 else (2/3,8/3): K(a+b,36,.74,.3); k>=16 and K(a+b,38,.56,.2)
for k in (1,8,12,14,16): K(8+4*k,49,.70,1.6)
for q in range(8): q%2 and K(8+q*.5,44,.50,.2)                    # bar 1: only the hi-hat under the trumpet
for q,(b,m) in enumerate([(3,38),(3.17,38),(3.33,48),(3.5,48),(3.67,45),(3.83,43)]): K(8+b,m,.55+.05*q,.3)
for k in (7,11,15):                                                  # fills into the next eight
    for q,m in enumerate((38,38,48,48,45,43)): K(8+4*k+3+q/6,m,.52+.05*q,.3)
fill=[(0,49,.85),(0,36,.85),(4,36,.85),(4,38,.75)]
b,gap=.75,.5
while b<6: fill.append((b,38,.48+.045*b+(.10 if len(fill)%4==0 else 0))); b+=gap; gap=max(.125,gap*.915)     # faster, and louder
for q in range(5): fill.append((2+q*.5,44,.5))
n=0; b=6
while b<9-.01: fill.append((b,(48,48,38,45,45,38,43,43,38,48,45,43)[n%12],.62+.02*(n%6)+(.14 if n%3==0 else 0))); (n%3==2) and fill.append((b,36,.66)); b+=1/6; n+=1
while b<12-.01: fill.append((b,38,.48+.14*(b-9)+(.08 if n%4==0 else 0))); (n%4==0) and fill.append((b,36,.70)); (n%8==0) and fill.append((b,49,.55)); b+=.125; n+=1
fill+=[(12,49,.95),(12,36,.95),(12,38,.85)]
for b,m,v in fill: note('drumS',8+4*18+b,m,1.8 if m==49 else .3,min(.95,v),0,.003)
# ---- and the way down: as the drums sped up, the saxophone now slows down, note by note, until it hands over the hook
for b,m,d,v in [(93,89,1/6,.66),(93+1/6,86,1/6,.60),(93+2/6,83,1/6,.60),(93.5,81,1/6,.58),(93+4/6,79,1/6,.56),(93+5/6,77,1/6,.54),(94,79,1/3,.56),(94+1/3,76,1/3,.50),(94+2/3,74,1/3,.48)]: note('alto',b,m,d,v)
def soft(b,m,d,v,leg=1.02): sing('saxS',b,m,d,min(.95,v*1.7),.01,leg)
for b,m,d,v in [(95,76,.55,.48),(95.55,72,.5,.42)]: soft(b,m,d,v)
for m in (43,53,59,62,65): sing('strings',92,m,2.6,.78,-.03)
for m in (43,53,57,60,64): sing('strings',94.5,m,1.55,.50,-.05)
for b,m,d,v in [(92,31,.95,.74),(93,43,.9,.62),(94,38,.9,.54),(95,35,.9,.48)]: note('bass',b,m,d,v)
for q,b in enumerate((92.5,93,93.33,93.5,94,94.5,95,95.55)): K(b,51,.50-.035*q,.6)
# it stays for the hook, sings the band into the waltz and answers there; brushes and bass keep a little of the pulse
for b,m,d,v in [(96,76,1.9,.36),(98,79,1.9,.36),(100,77,1.9,.35),(102,74,1.9,.33),(104,71,3.7,.32),(108,70,1.5,.36),(109.5,69,.5,.33),(110,67,1.9,.33)]: soft(b,m,d,v)
for q in range(8): note('drums',96+2*q+1,40,.4,.26-.015*q,.012); note('drums',96+2*q,42,.2,.22-.012*q); q<4 and note('drums',96+2*q+1.575,42,.2,.17)
for k in range(8):
    a=112+3*k; f=1-.03*k; root,vo=H[W1[k]]
    note('drums',a+1,40,.3,.20*f,.01); note('drums',a+2,40,.3,.23*f,.01); note('drums',a,42,.2,.16*f); note('bass',a,low(root),2.2,.46*f)
for b,m,d,v in [(112+9+1,70,.9,.34),(112+9+2,74,.95,.34),(112+12,72,1.9,.26),(112+15,76,1.9,.26),(112+21+1,70,.9,.32),(112+21+2,72,.95,.32)]: soft(b,m,d,v)
# what every round has in movement 1, and what only the first three have
M0,M9=tm(8)-.055,tm(96)-.055; ev=[(('mid',)+e[1:]) if e[0]=='band' and M0<=e[2]<M9 else e for e in ev]
ROUNDS=[('band','mid','two','head'),('band','mid','walk','lift','left','solo_piano'),('band','mid','walk3','drive','jabs','solo_sax'),('band','solo_epic')]
ev=[('solo_epic',)+e[1:] if e[0]=='epic' else e for e in ev]
if __name__=='__main__':
    from collections import Counter
    print(LEN/SR,'s a round'); print(Counter(e[0] for e in ev)); print('rubs',rubs); print('clash',*clash,sep='\n  ')
    for i in sorted({e[1] for e in ev}): m=[e[4] for e in ev if e[1]==i]; print(i,min(m),max(m),'longest',round(max(e[3]-e[2] for e in ev if e[1]==i),2))
    
