# Reads the public hack file as data and writes a patch table; runs no downloaded code.
import sys,hashlib,struct
ini,dolf,outf=sys.argv[1:]
hs=[]
for l in open(ini):
    l=l.split('#')[0].strip()
    if not l: continue
    if l[0]=='[': hs.append({'p':[]}); continue
    k,v=l.split('=',1); h=hs[-1]
    if k=='offset': h['p'].append([int(v,16),b''])
    elif k=='patch': h['p'][-1][1]+=b''.join(struct.pack('>I',int(x,16)) for x in v.split(',') if x)
    else: h[k]=int(v)
raw=open(dolf,'rb').read(); f=struct.unpack('>54I',raw[:216])
secs=[(f[18+i],f[i],f[36+i]) for i in range(18) if f[36+i]]
def off(a):
    for s,o,n in secs:
        if s<=a<s+n: return o+a-s
    raise SystemExit('not in menu '+hex(a))
sha={513:'26116613f624061ba99c8d1a299aaa6efa85670d',514:'2ebea6ed22473857ed64b12daa71ae2d1ed61708',512:'c94c8e671854d56fa2abd4c4c886e6c62a2c7f0e'}
assert hashlib.sha1(raw).hexdigest()==sha[513]
print(sorted(sha),[(h['minversion'],h['maxversion'],h['amount'],[(hex(a),len(b)) for a,b in h['p']]) for h in hs])
out=['/* Generated from gc_cursor_hack.ini v1.2, github.com/Zeldocto/gc-wiimenu-cursor. */']
for h in hs:
    v=h['minversion']; assert v==h['maxversion'] and v in sha and len(h['p'])==h['amount']==7
    b=b''.join(struct.pack('>II',a,len(x))+x for a,x in h['p'])
    out.append('static const u8 patch_%d[] __attribute__((aligned(4))) = {%s};'%(v,','.join(map(str,b))))
hx=lambda s:','.join('0x%02x'%c for c in s)
out.append('static const struct { int version; const u8 *patches; u32 size; u8 sha1[20]; } menus[] = {')
out+=[' {%d, patch_%d, sizeof patch_%d, {%s}},'%(h['minversion'],h['minversion'],h['minversion'],hx(bytes.fromhex(sha[h['minversion']]))) for h in hs]
out.append('};')
# Every part of 4.3U the add-on replaces, calls or relies on. A menu altered elsewhere still passes.
reg=[(a,len(x)) for a,x in [h for h in hs if h['minversion']==513][0]['p']]
reg+=[(0x81337500,0x300),(0x81368918,0x200),(0x81368EA4,0x100),(0x8136979C,0x100),(0x81378BFC,0x100),(0x8136D8A8,0x80),(0x81336308,0x80),(0x8157AA24,0x100),(0x81587984,0x100),(0x81576930,0x200),(0x815765C0,0x80),(0x81330334,0x30),(0x8151EE64,0x60),(0x81569FB4,0x40),(0x814B4564,0x104),(0x814B3A28,0x140),(0x81671704,0x48),(0x81330124,0x20)]
out.append('static const struct { u32 offset, size; u8 sha1[20]; } parts_513[] = {')
out+=[' {0x%x, 0x%x, {%s}},'%(off(a),n,hx(hashlib.sha1(raw[off(a):off(a)+n]).digest())) for a,n in reg]
out.append('};')
open(outf,'w').write('\n'.join(out)+'\n')
