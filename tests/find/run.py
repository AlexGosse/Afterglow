"""Search made-up SD and USB drives with the menu's own code: odd folders and names, moved and deleted
games, other drives, cut-short searches, thousands of games.

run.py TREE: the Nintendont sources with nintendont/start-menu.patch applied. Needs gcc and libpng.
"""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
TREE = Path(sys.argv[1]).resolve()
TEMP = tempfile.TemporaryDirectory()
TMP = Path(TEMP.name)


def build():
    fat = TMP / 'fat'
    shutil.copytree(TREE / 'fatfs', fat)
    conf = (fat / 'ffconf.h').read_text(errors='replace')
    for name, value in (('_USE_MKFS', 1), ('_MAX_SS', 512)):
        conf = '\n'.join(f'#define {name} {value}' if line.split()[:2] == ['#define', name] else line for line in conf.splitlines())
    (fat / 'ffconf.h').write_text(conf + '\n')
    types = (fat / 'integer.h').read_text(errors='replace')     # long is longer here than on the Wii
    for old, new in (('unsigned long long', 'QUAD'), ('unsigned long', 'unsigned int'), ('typedef long', 'typedef int'), ('QUAD', 'unsigned long')):
        types = types.replace(old, new)
    (fat / 'integer.h').write_text(types)
    loader = TREE / 'loader'
    subprocess.run(['gcc', '-g', '-O1', '-fsanitize=address,undefined', '-w', '-DHOST', f'-I{HERE}/inc', f'-I{fat}', f'-I{loader}/include',
                    HERE / 'host.c', HERE / 'stubs.c', *(loader / f'source/{n}.c' for n in ('shelf', 'shelffix', 'find', 'favorite')),
                    fat / 'ff.c', fat / 'ff_utf8.c', fat / 'option/ccsbcs.c', '-lpng', '-lm', '-o', TMP / 'sim'], check=True)


build()

def sim(cmds,usb=True,env={},clean=False,name='a'):
    if clean:
        for f in ('sd','usb'):
            try: os.unlink(TMP/f'{name}.{f}')
            except FileNotFoundError: pass
    r=subprocess.run([TMP/'sim', TMP/f'{name}.sd', TMP/f'{name}.usb' if usb else '-'],input='\n'.join(cmds)+'\n',text=True,capture_output=True,env={**os.environ,'ASAN_OPTIONS':'detect_leaks=0',**env})
    if r.returncode or 'runtime error' in r.stderr: print(r.stdout[-1500:],r.stderr[-3000:]); raise SystemExit('FAIL')
    return r.stdout
USUAL=['sd:/wbfs','usb:/wbfs','sd:/games','usb:/games','sd:/roms/snes','usb:/roms/snes','sd:/menu_apps','sd:/wiiflow/codes/gct']
def fnv(h,c): return ((h^c)*0x01000193)&0xffffffff
def sig(names):   # names: {folder:[entries]}
    h=0x811C9DC5
    for f in USUAL:
        for c in f.encode(): h=fnv(h,c)
        s=0
        for n in names.get(f,[]):
            x=0x811C9DC5
            for c in n.encode(): x=fnv(x,c-32 if 97<=c<=122 else c)
            s=(s+x)&0xffffffff
        for i in (24,16,8,0): h=fnv(h,(s>>i)&255)
    return h
def shelf(lines=(),names={}):
    return 'text|sd:/wiiflow/shelf.txt|#shelf 1^%d^%08X~'%(len(lines),sig(names))+''.join('#folder^%s~'%f for f in USUAL)+''.join(l.replace('\t','^')+'~' for l in lines)
def paths(out): return [l.split('\t')[3] for l in out.splitlines() if l.count('\t')>=5]
def games(out): return [l for l in out.splitlines() if l.count('\t')>=5]
def ini(n,magic,dol,args): return f'text|sd:/wiiflow/plugins/{n}.ini|[PLUGIN]~magic={magic}~romDir=roms/{n}~fileTypes=.{n}!.zip~dolFile={dol}~arguments={args}~coverFolder={n}~'
BASE=['put|sd:/wiiflow/plugins/fceugx.dol|x',ini('nes','4e455331','fceugx.dol','{device}:/{path}!{name}!{loader}'),
      'put|sd:/menu_apps/Tool/boot.dol|x']

# a stranger's drive: nothing in the usual folders
c=BASE+[shelf(names={'sd:/menu_apps':['Tool']}).replace('#shelf 1^0','#shelf 1^1')+'APP^^Tool^sd:/menu_apps/Tool^^sd:/menu_apps/Tool/boot.dol~'.replace('~','')+'~',
 'put|usb:/My Stuff/Wii/Zelda [RZDE01].wbfs|wbfs|RZDE01',
 'put|usb:/My Stuff/Wii/Galaxy/RMGE01.wbfs|wbfs|RMGE01',
 'put|usb:/GC/Kart Double Dash.iso|gc|GM4E01',
 'put|usb:/GC/GALE01.gcm|gc|GALE01',
 'put|usb:/GC/Wind Waker.ciso|ciso|GZLE01',
 'put|usb:/GC/RE4 (Disc 1).iso|gc|G4BE08','put|usb:/GC/RE4 (Disc 2).iso|gc2|G4BE08',
 'put|usb:/loose.iso|wii|RSPE01',
 'put|usb:/Emu/NES/Mega Man (USA).nes|nes','put|usb:/Emu/NES/zipped.zip|zip|Contra.nes','put|usb:/Emu/NES/readme.zip|zip|notes.txt',
 'put|usb:/Emu/n64/Deep/Deeper/Mario 64.z64|z64','put|usb:/Emu/n64/Deep/Deeper/broken.z64|zero',
 'put|sd:/Pok\u00e9mon/Red.gb|gb','put|sd:/Pok\u00e9mon/Ruby.gba|gba','put|sd:/x/one/Chrono.sfc|snes','put|sd:/x/two/Metroid.smc|snes',
 'put|usb:/backup/copy/Zelda again.wbfs|wbfs|RZDE01',
 'put|usb:/.Trashes/a.nes|nes','put|usb:/movies/film.iso|zero','put|usb:/nand/title/ticketless.nes|nes','put|usb:/nand/ticket/x.nes|nes',
 'run','list','cat|sd:/wiiflow/found.txt']
o=sim(c,clean=True)
g=paths(o); assert len([x for x in games(o)])==16, len(games(o))
o=sim(['run']); assert 'writes=0' in o and 'games=16' in o
# a game in a place where there was none, one gone, one moved
o=sim(['put|usb:/Brand/New/Place/Kirby.wbfs|wbfs|SUKE01','rm|usb:/GC/Kart Double Dash.iso','mv|usb:/loose.iso|usb:/movies/loose.iso','run','list'])
p=paths(o); assert 'usb1:/Brand/New/Place/Kirby.wbfs' in p and 'usb1:/movies/loose.iso' in p and not any('Double' in x for x in p) and len(p)==16
# without the drive, then with it
a=sim(['cat|sd:/wiiflow/shelf.txt']); o=sim(['run','list'],usb=False); assert not any('usb' in x for x in paths(o)) and len(paths(o))==5
assert a==sim(['cat|sd:/wiiflow/shelf.txt']); o=sim(['run']); assert 'games=16' in o
print('ok a stranger\'s drive')
OK=lambda m:print('ok',m)
W='WII\tRMCE01\tMario Kart Wii\tusb1:/wbfs/Mario Kart Wii [RMCE01]/RMCE01.wbfs\t\tsd:/apps/wiiflow/games.dol\tplay=x'
A='APP\t\tTool\tsd:/menu_apps/Tool\t\tsd:/menu_apps/Tool/boot.dol'
N={'sd:/menu_apps':['Tool'],'usb:/wbfs':['Mario Kart Wii [RMCE01]'],'usb:/games':['Odd Name','Flat.iso']}
base=BASE+['put|usb:/wbfs/Mario Kart Wii [RMCE01]/RMCE01.wbfs|wbfs|RMCE01','put|usb:/games/Odd Name/Odd Name.iso|gc|GODE01','put|usb:/games/Flat.iso|gc|GFLE01']
FIRST=[shelf([W,A],N)]
def ps(o): return sorted(paths(o))
# usual list that doesn't know odd names in its own folders
o=sim(base+FIRST+['run','list'],clean=True); p=ps(o)
assert len(p)==4 and 'usb1:/games/Flat.iso' in p and 'usb1:/games/Odd Name/Odd Name.iso' in p,o; OK('odd names in games/')
# another odd one there, and a normal one: no need for the games list program
o=sim(['put|usb:/games/Flat2.iso|gc|GF2E01','put|usb:/games/Norm [GNOE01]/game.iso|gc|GNOE01','put|usb:/wbfs/New.wbfs|wbfs|RNEE01','run','list']); p=ps(o)
assert 'valid=1' in o and len(p)==7,o; OK('mixed new ones')
before=sim(['cat|sd:/wiiflow/shelf.txt'])
# the games list program wrote its own list again: the rest comes back
N2={**N,'usb:/games':['Odd Name','Flat.iso','Flat2.iso','Norm [GNOE01]'],'usb:/wbfs':N['usb:/wbfs']+['New.wbfs']}
L=[l for l in before.splitlines() if 'Norm' in l or 'New.wbfs' in l or 'Tool' in l or 'Kart' in l]
o=sim([shelf(L,N2),'run','list']); assert ps(o)==p,o; OK('after a rewrite')
# deleted in both kinds of folder
o=sim(['rm|usb:/games/Flat.iso','rm|usb:/wbfs/New.wbfs','run','list']); assert len(ps(o))==5 and 'valid=1' in o,o; OK('deleted')
# a copy of a game that is in the list, then the first one goes
o=sim(['put|usb:/backup/Kart.wbfs|wbfs|RMCE01','run','list']); assert len(ps(o))==5; 
o=sim(['rm|usb:/wbfs/Mario Kart Wii [RMCE01]/RMCE01.wbfs','rm|usb:/wbfs/Mario Kart Wii [RMCE01]','run','list']); o2=sim(['run','list'])
assert 'usb1:/backup/Kart.wbfs' in ps(o2),(o,o2); OK('copy takes over')
# Brawl elsewhere with Project M
o=sim(base+['put|sd:/wiiflow/codes/gct/RSBE01.gct|x','put|usb:/iso/Brawl.iso|wii|RSBE01',shelf([W,A],{**N,'sd:/wiiflow/codes/gct':['RSBE01.gct']}),'run','list'],clean=True)
assert o.count('Brawl.iso')==4 and '\tProject M\t' in o,o
o=sim(['run','put|usb:/games/Flat3.iso|gc|GF3E01']); o=sim(['run','list']); assert 'valid=1' in o and o.count('\tProject M\t')==1 and 'Flat3' in o; OK('Project M')
# another USB drive
os.unlink(TMP/'a.usb'); o=sim(['put|usb:/q/one.nes|nes','put|usb:/q/two.nes|nes','run','list','cat|sd:/wiiflow/found.txt'],env={'SERIAL':'99'})
assert 'folder\tusb:/q' in o and 'usb:/iso' not in o and 'two.nes' in o,o; OK('other drive')
# a big, cut-short walk
c=base+FIRST+[f'put|usb:/c/Folder{i//30}/Sub{i}/Game number {i}.iso|{"wii" if i%2 else "gc"}|{"R" if i%2 else "G"}{i:03d}01' for i in range(150)]
c+=[f'put|usb:/roms/all/Title {i} (USA).nes|nes' for i in range(600)]+[f'put|sd:/r/{i%7}/{i}.gba|gba' for i in range(200)]+[f'put|sd:/junk/{i}.iso|zero' for i in range(300)]
sim(c,clean=True); last=0
for k in range(60):
    o=sim(['run|200','list']); n=len(paths(o)); assert n>=last,(n,last); last=n
    if 'state=3' in o: break
assert last==954,last
OK('resumed')
o=sim(['again','run','list']); assert len(paths(o))==954
g=games(o); order=['GC','WII','SNES','NES','N64','GBA','APP']; keys=[(order.index(l.split('\t')[0]),l.split('\t')[2].lower()) for l in g]; assert keys==sorted(keys); OK('sorted')
c=sim(base+FIRST+[x for x in c if 'usb:/c' in x or 'roms/all' in x or 'sd:/' in x]+['run'],clean=True); assert 'games=954' in c
# the same in one go with 4000: capped, still valid
o=sim(base+FIRST+[f'put|usb:/roms/all/T{i}.nes|nes' for i in range(3500)]+['run'],clean=True); assert 'valid=1' in o
o=sim(['run']); assert 'valid=1' in o and 'writes=0' in o,o; OK('thousands')
# exFAT: emulator games, no Wii discs
o=sim(['put|usb:/a/x.nes|nes','put|usb:/a/y.nes|nes','put|usb:/a/w.iso|wii|RAAE01',shelf([A],{'sd:/menu_apps':['Tool']}),'put|sd:/menu_apps/Tool/boot.dol|x','run','list'],clean=True,env={'EXFAT':'1'}); assert 'x.nes' in o and 'y.nes' in o and 'RAAE01' not in o,o; OK('exFAT')
# Slippi Online: its program and an original Melee bring it into the list, right after Melee, and never into the file
M='GC\tGALE01\tSuper Smash Bros. Melee\tusb:/games/MELEE [GALE01]/game.iso\t\tsd:/apps/nintendont/boot.dol'
X='GC\tGALE01\t20XX\tusb:/games/20XX [GALE01]/game.iso\t\tsd:/apps/nintendont/boot.dol'
Z='GC\tGZLE01\tZelda\tusb:/games/Zelda [GZLE01]/game.iso\t\tsd:/apps/nintendont/boot.dol'
S='GC\t\tSlippi Online\tsd:/menu_apps/SlippWii\tsd:/p.png\tsd:/menu_apps/SlippWii/boot.dol'
O='put|sd:/apps/wiiflow/bins/slippi-online.dol|x'
def drive(lines,apps=('Tool',)):
    gs=[l.split('\t')[3].split('/')[2] for l in lines if 'usb:/games' in l]
    return BASE+[f'put|usb:/games/{g}/game.iso|gc|{g[-7:-1]}' for g in gs]+[f'put|sd:/menu_apps/{a}/boot.dol|x' for a in apps]+[shelf(lines,{'sd:/menu_apps':list(apps),'usb:/games':gs})]
SHOW=['run','save','list','cat|sd:/wiiflow/shelf.txt']
def both(o):    # what is shown, what is in the file
    i=o.index('#shelf 1'); return games(o[:i]),[l for l in games(o[i:]) if l[0]!='#'],o[i:].splitlines()[0]
was,f0,h0=both(sim(drive([M,Z,A])+SHOW,clean=True)); assert len(was)==3 and f0==[M,Z,A],(was,f0)
got,f,h=both(sim([O]+SHOW)); assert f==f0 and h==h0,(h0,h,f)
assert got==[M,'GC\t\tSlippi Online\tsd:/apps/wiiflow/bins\t@online\tsd:/apps/wiiflow/bins/slippi-online.dol\tafterglow=usb:/games/MELEE [GALE01]/game.iso',Z,A],got
got,f,h=both(sim(['put|usb:/new/Kart.iso|gc|GM4E01']+SHOW)); assert len(got)==5 and len(f)==4 and not any('Slippi' in l for l in f) and int(h.split('\t')[1])==4,(got,f,h)
got,f,h=both(sim(drive([X,Z,A])+[O]+SHOW,clean=True)); assert got==[X,Z,A],got     # a changed Melee isn't enough
got,f,h=both(sim(drive([X,M,A])+[O]+SHOW,clean=True)); assert 'Slippi' in got[2] and 'MELEE' in got[2],got
got,f,h=both(sim(drive([M,S,A],('SlippWii','Tool'))+SHOW,clean=True)); assert got==[M,S,A],got
got,f,h=both(sim([O]+SHOW)); assert len(got)==3 and got[1]==S.replace('sd:/menu_apps/SlippWii/boot.dol','sd:/apps/wiiflow/bins/slippi-online.dol\tafterglow=usb:/games/MELEE [GALE01]/game.iso'),got
assert f==[M,S,A],f
got,f,h=both(sim(['rm|sd:/apps/wiiflow/bins/slippi-online.dol']+SHOW)); assert got==[M,S,A] and f==[M,S,A],got
OK('Slippi Online')
# nothing at all
o=sim([shelf([],{}),'run','list'],clean=True); assert 'valid=1' in o and 'games=0' in o
o=sim(['put|usb:/n/a.nes|nes','run','list']); assert 'games=1' in o; OK('from nothing')
# a new card from installer/, with games where it puts them, and no list program or old emulators
seed='text|sd:/wiiflow/shelf.txt|'+(HERE/'../../installer/card/shelf.txt').read_text().strip().replace('\t','^').replace('\n','~')+'~'
new=['put|sd:/apps/wiiflow/boot.dol|x','put|sd:/apps/wiiflow/games.dol|x',seed,
 'put|usb:/wbfs/Mario Kart Wii [RMCE01]/RMCE01.wbfs|wbfs|RMCE01','put|usb:/games/Double Dash [GM4E01]/game.iso|gc|GM4E01',
 'put|usb:/games/RE4 [G4BE08]/game.iso|gc|G4BE08','put|usb:/games/RE4 [G4BE08]/disc2.iso|gc2|G4BE08',
 'put|usb:/roms/nes/Mega Man.nes|nes','put|usb:/roms/snes/Chrono.sfc|snes','put|usb:/roms/n64/Mario 64.z64|z64',
 'put|usb:/roms/gb/Red.gb|gb','put|usb:/roms/gba/Ruby.gba|gba','put|sd:/roms/gba/Emerald.gba|gba','run','list']
o=sim(new,clean=True); p=ps(o)
assert len(p)==9 and 'usb1:/games/RE4 [G4BE08]/game.iso' in p and 'sd:/roms/gba/Emerald.gba' in p,o
# more games later
o=sim(['put|usb:/wbfs/Zelda [RZDE01]/RZDE01.wbfs|wbfs|RZDE01','put|usb:/roms/nes/Contra.nes|nes','run','list']); assert len(ps(o))==11,o
# and a card without any game
o=sim(new[:3]+['run','list'],clean=True); assert not ps(o),o; OK('a new card from the installer')
print('PASS')
