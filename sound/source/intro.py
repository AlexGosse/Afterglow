"""Afterglow's opening: a sunset in one breath. A warm F chord turns to minor while nine notes sink like the light, and it settles
on the tune's first bar; then guitar and strings rest there until the menu music is loaded and takes over, straight with the tune.
Same tempo, chords and players as score.py. An original piece. Build it with: python3 bank.py <work directory> <out.agband> intro
Three rounds of four bars: the lead-in (it ends with the first round; the player starts at its first note), the landing, and the rest, which repeats."""
import numpy as np
from score import H,sw,SR
BEAT=.5625; LEN=16*18000; LEAD=1.75                               # the landing comes 1.75 s after the opening starts
STEP=5; REC=dict(piano=(16000,(58,)),vibes=(16000,(60,)),strings=(16000,(66,)),guitar=(16000,(56,)),sax=(20000,(88,)),bass=(12000,(78,)))   # it is part of the program, so it stays small
rng=np.random.default_rng(11); ev=[]; LAYER='lead'; EASE=dict(lead=.84,land=.80)
def at(b): return b*BEAT
def note(ins,t,m,sec,v,late=0.,loose=.005,swell=0):               # start and length in seconds
    a=max(0,t+late+rng.normal(0,loose)); ev.append((LAYER,ins,a,a+max(.05,sec),int(m),int(np.clip(v*EASE.get(LAYER,1)*127*(1+rng.normal(0,.03)),8,120)),swell,''))
# ---- the light sinks
T=16*BEAT-LEAD; TURN=.75
note('bass',T+.25,41,TURN-.28,.30,0,0); note('bass',T+TURN,41,.96,.34)
for q,m in enumerate((60,57,53,64,67)): t=.07*q; note('strings',T+t,m,TURN-t+.02,.30+.035*q,0,0,1)   # it glows up out of nothing
for m in (53,56,60,62,67): note('strings',T+TURN,m,LEAD-TURN-.02,.40,0,.004,1)
for q,m in enumerate((41,48,57,64)): note('piano',T+.30+.04*q,m,.6,.24+.01*q)
for q,m in enumerate((53,56,62)): note('guitar',T+TURN+.03*q,m,.9,.30)
t=T+.76
for q,m in enumerate((86,84,80,79,77,74,72,68,65)):               # one for each letter of the name, slower and slower
    note('piano',t,m,.75,.40-.012*q,0,.002); m<80 and q%2 and note('vibes',t+.004,m,.9,.26-.012*q,0,.002); t+=.057+.0062*q
# ---- the landing: the tune's first four notes, and an answer from the saxophone
LAYER='land'
for q,m in enumerate((36,48,55)): note('piano',.018*q,m,1.6,.44,0,0)
for b,m,d in [(0,67,.45),(.5,69,.8),(1.5,64,.45),(2,67,1.9)]: note('piano',at(sw(b)),m,at(d*1.05),.50 if b in(0,2) else .45,.012); note('vibes',at(sw(b)),m,min(1.1,at(d*1.2)),.34 if b in(0,2) else .30,.016)
for b,m,d,v in [(4,72,.45,.40),(4.5,74,.95,.44),(5.5,69,.45,.36),(6,72,1.7,.42)]: note('saxS',at(sw(b)),m,at(d),v,.012,.004,1)
note('bass',0,36,at(2.6),.58,0,0)
# ---- the rest: guitar, strings and bass, as the menu music begins
LAYER='rest'; bars=[['CM9'],['Dm9','Gs'],['Am9'],['Dm7','G13']]
for k,bar in enumerate(bars):
    o=4*k
    for b,v,d in ([(0,.48,1.3),(1.5,.38,.45),(3,.42,.8)] if k%2==0 else [(.5,.38,.9),(2,.46,1.2),(3.5,.36,.45)]):
        ch=H[bar[-1] if b>=2 else bar[0]][1]
        if b==3.5: ch=H[bars[(k+1)%4][0]][1]
        for j,m in enumerate(ch): note('guitar',at(o+sw(b)),m,at(d),v*(1.06 if j==len(ch)-1 else .9),.007*j)
    for q,c in enumerate(bar):
        d=4/len(bar)
        for m in H[c][1][:3]: note('strings',at(o+q*d),m,at(d)*.98,.40,0,.004,1)
        if k: note('bass',at(o+q*d),H[c][0],at(1.4),.56)
LAYER='again'                                                     # from the second time on
note('bass',0,36,at(2.6),.54,0,0)
for b,m,v in [(2.5,79,.28),(3,76,.26),(10.5,76,.28),(11,72,.26),(14.5,74,.24)]: note('vibes',at(sw(b)),m,.95,v)
ROUNDS=[('lead',),('land','rest'),('rest','again')]
