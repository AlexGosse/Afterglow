"""Sets every player's level so that round 1 has the balance of the approved mix; the soloists get their own targets."""
import sys,json,subprocess,numpy as np,bank,two_movements as t
from concurrent.futures import ThreadPoolExecutor
SR=32000; N=t.LEN; f=np.fft.rfftfreq(N,1/SR); names=list(bank.PLAY); d='bank'; bl=lambda y:(y**2).mean(0)[:N//3200*3200].reshape(-1,3200).mean(1)
def old(i):
    p,b,db,pan,send,edge=t.INS[i]; x=np.load(f'two/{i}.npy').astype(float); e=bl(x); g=10**(db/20)/np.sqrt(e[e>e.max()*1e-3].mean()); X=np.fft.rfft(x*g,axis=1)/np.sqrt(1+(f/edge)**4)*(f**2/(f**2+(30 if i=='bass' else 90)**2)); x=np.fft.irfft(X,N,axis=1); return i,np.sqrt((x.mean(0)**2).mean()*1.0),send
def play(first,rounds,*o):
    out=f'/tmp/c_{first}_{"_".join(map(str,o))}.raw'; r=subprocess.run(['/tmp/render',d+'/a.agband',out,str(first),str(rounds),*map(str,o)],check=True,capture_output=True,text=True); return np.fromfile(out,'<i2').reshape(-1,2).T/32768.,r.stderr
g={n:.3 for n in names}
if __name__=='__main__':
    bank.build(d,d+'/a.agband',g)
    with ThreadPoolExecutor(4) as ex:
        O=list(ex.map(old,t.INS)); jobs=[(n,0) for n in t.INS]+[('pianoS',1),('saxS',2)]+[(n,3) for n in('tpt','alto','brass','kit','drumS')]
        P=dict(zip([j[0] for j in jobs],ex.map(lambda j:play(j[1],1,names.index(j[0]),0)[0],jobs)))
    want={i:r for i,r,_ in O}; total=.70                          # the whole band, for the final level
    for i in want: g[i]*=want[i]/np.sqrt((P[i]**2).mean()/1.0)*total
    act=lambda y:(lambda e:np.sqrt(e[e>e.max()*1e-3].mean()))(bl(y))
    for i in('flute','violins','strings'): g[i]*=1.12
    for n,db in dict(pianoS=-17,saxS=-17.5,tpt=-19.5,alto=-21,brass=-22.5,kit=-23,drumS=-15).items(): g[n]*=10**(db/20)/act(P[n])*total
    json.dump(g,open(d+'/gains.json','w')); print({k:round(v,2) for k,v in g.items()}); print(bank.build(d,d+'/a.agband',g)['total'])
