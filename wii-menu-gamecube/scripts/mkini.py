import json,struct,sys
from pathlib import Path
R=Path(sys.argv[1]) # the build folder of addon/tools/build.py
O=Path(sys.argv[2]) # the .ini to write
L=[]
for v in (512,513,514):
    d=R/f'v{v}'; j=json.load(open(d/'gc_hook.json'))
    ps=[(j['code_addr'],(d/'gc_hook.bin').read_bytes()),(j['data_addr'],(d/'gc_data.bin').read_bytes()),(j['extra']['code2']['addr'],(d/'gc_code2.bin').read_bytes())]
    ps+=[(s['addr'],struct.pack('>I',s['new'])) for s in j['sites'].values()]
    L+=['[GameCube Controller Cursor]',f'maxversion={v}',f'minversion={v}','amount=7']
    for a,b in ps: L+=[f'offset=0x{a:08x}','patch='+','.join('0x%08X'%x for x in struct.unpack('>%dI'%(len(b)//4),b))]
O.write_text('\n'.join(L)+'\n')
