import numpy as np,wave,two_movements as t
from calibrate import play
from concurrent.futures import ThreadPoolExecutor
with ThreadPoolExecutor(4) as ex: R=list(ex.map(lambda r:play(r,1),range(4)))
w=wave.open('chk/music.wav'); old=np.frombuffer(w.readframes(9**9),'<i2').reshape(-1,2).T/32768.
marks=[('intro',0,8),('A',8,40),('A2a',40,56),('A2b',56,72),('Ba',72,84),('Bb',84,96),('hook',96,104),('into',104,112),('W1',112,136),('W2',136,160),('W3',160,184),('back',184,190)]
print('%8s'%''+''.join('%7s'%m[0] for m in marks))
def row(n,y): print('%8s'%n+''.join('%7.1f'%(10*np.log10((y[:,int(t.tm(a)*32000):int(t.tm(b)*32000) if b<190 else t.LEN]**2).mean()+1e-9)) for _,a,b in marks),' peak %.2f'%abs(y).max())
row('approved',old)
for i,(y,e) in enumerate(R): row(f'round {i+1}',y); print(e.strip())
def bands(y): S=(abs(np.fft.rfft(y.mean(0)))**2); f=np.fft.rfftfreq(y.shape[1],1/32000); return [round(10*np.log10(S[(f>=a)&(f<b)].sum()/S.sum()),1) for a,b in((30,120),(120,250),(250,500),(500,1000),(1000,2000),(2000,4000),(4000,8000),(8000,16000))]
print('bands approved',bands(old)); [print('bands round',i+1,bands(y)) for i,(y,e) in enumerate(R)]
print('width',[round(np.corrcoef(y)[0,1],2) for y in [old]+[r[0] for r in R]])
def env(y): return np.sqrt(np.convolve((y**2).mean(0),np.ones(1600)/1600,'same')[::800])
print('loudness curve of round 1 against the approved one, correlation',np.corrcoef(env(old),env(R[0][0]))[0,1].round(3))
