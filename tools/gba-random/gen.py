import random,sys
seed,n,un=int(sys.argv[1]),int(sys.argv[2]),int(sys.argv[3]); R=random.Random(seed); o=[]
o.append('.syntax unified\n.cpu arm7tdmi\n.thumb\n.section .rodata\n.balign 1024\n.global table\ntable:')
o+= ['.word 0x%08x'%R.getrandbits(32) for _ in range(512)]
o.append('.text')
fr=[4,5,6,7]
def load():
    b=R.choice([0,0,0,1,2]); d=R.choice(fr); k=R.choice(['ldr','ldrh','ldrb','ldrsb','ldrsh']); al={'ldr':4,'ldrh':2,'ldrsh':2}.get(k,1)
    if un: al=1
    if k in('ldrsb','ldrsh') or R.random()<.4:
        x=R.randrange(64)//al*al
        return [f'movs r3,#{x}',f'{k} r{d},[r{b},r3]']
    step={'ldr':4,'ldrh':2,'ldrb':1}[k]; return [f'{k} r{d},[r{b},#{R.randrange(15)*step}]']
def one():
    t=R.random(); d,s,m=(R.choice(fr) for _ in range(3))
    if t<.35: return load()
    if t<.42:
        k=R.choice(['str','strh','strb']); return [f'{k} r{d},[r1,#{R.randrange(15)*{"str":4,"strh":2,"strb":1}[k]}]']
    if t<.46: return [f'ldmia r0!,{{{",".join("r%d"%x for x in fr if R.random()<.5) or "r4"}}}']
    if t<.49:
        a,b=sorted(R.sample(fr,2)); return [f"push {{r1,r{a},r{b}}}",f"pop {{r1,r{a},r{b}}}"]
    if t<.52: return [f'ldr r{d},=0x{R.getrandbits(32):08x}']
    if t<.62: return [f'{R.choice(["lsls","lsrs","asrs"])} r{d},r{s},#{R.randrange(1,32)}']
    if t<.72: return [f'{R.choice(["adds","subs"])} r{d},r{s},'+(f'r{m}' if R.random()<.5 else f'#{R.randrange(8)}')]
    if t<.80: return [f'{R.choice(["movs","cmp","adds","subs"])} r{d},#{R.randrange(256)}']
    if t<.94:
        k=R.choice(['ands','eors','adcs','sbcs','tst','rsbs','cmp','cmn','orrs','muls','bics','mvns','lsls','lsrs','asrs','rors'])
        if k=='rsbs': return [f'rsbs r{d},r{s},#0']
        if k in('tst','cmp','cmn','mvns'): return [f'{k} r{d},r{s}']
        if k=='muls': return [f'muls r{d},r{s},r{d}'] if d!=s else ['nop']
        return [f'{k} r{d},r{d},r{s}']
    if t<.97: return [f'mov r{R.choice([9,10])},r{d}',f'add r{s},r{s},r{R.choice([9,10])}']
    return None
for f in range(n):
    o+= [f'.balign 4\n.thumb_func\nf{f}:','push {r4-r7,lr}','mov r4,r8\nmov r5,r9\nmov r6,r10\npush {r4-r6}','adds r3,r0,#0',"mov r9,r0\nmov r10,r0",
         'ldr r0,=table+%d'%(R.randrange(256)*4),'ldr r2,=table+%d+0x%x'%(R.randrange(256)*4,R.choice([0,0x2000000,0x4000000]))]
    o+= [f'ldr r{x},=0x{R.choice([0,1,0x80000000,R.getrandbits(32)]):08x}' for x in fr]
    o+= [f'movs r3,#{R.randrange(3,7)}','mov r8,r3',f'L{f}:']
    lab=0
    for _ in range(R.randrange(4,26)):
        x=one()
        if x is None:
            o.append(f'b{R.choice("eq ne cs cc mi pl vs vc hi ls ge lt gt le".split())} S{f}_{lab}'); o+=load(); o.append(f'S{f}_{lab}:'); lab+=1
        else: o+=x
    for i,x in enumerate([0,3,4,5,6,7]): o.append(f'str r{x},[r1,#{64+4*i}]')
    for i,(c,nc) in enumerate((('vs','vc'),('eq','ne'),('cs','cc'),('mi','pl'))): o+= [f'b{nc} T{f}_{i}',f'str r1,[r1,#{96+4*i}]',f'T{f}_{i}:']
    o+= ['mov r3,r8','subs r3,#1','mov r8,r3',f'bne L{f}','pop {r4-r6}\nmov r8,r4\nmov r9,r5\nmov r10,r6','pop {r4-r7}','pop {r3}\nbx r3','.ltorg']
o.append('.section .rodata\n.balign 4\n.global funcs\nfuncs:'); o+=[f'.word f{f}' for f in range(n)]
open('t.s','w').write('\n'.join(o)+'\n')
