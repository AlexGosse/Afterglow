"""Package the Wii menu artifact in a checkout of the updates branch."""
import base64
import hashlib
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

here = Path(__file__).resolve().parent
updates = Path('updates')
patch = (here / 'start-menu.patch').read_bytes()
number = re.search(rb'^\+#define UPDATE_NUMBER\s+"([1-9]\d{0,3})"', patch, re.M)[1].decode()
manifest = updates / 'afterglow-v2.txt'
dest = updates / number
if manifest.exists():
    previous = int(manifest.read_bytes().splitlines()[1].split()[1])
    if int(number) <= previous:
        sys.exit('Increase UPDATE_NUMBER before publishing a new menu.')
if dest.exists() or int(number) < 29:
    sys.exit('Refusing to overwrite a published build.')
point = bytes(int(h,16) for h in re.findall(rb'0x(..)', re.search(rb'^\+#define GH_KEY .+', patch, re.M)[0]))
base = Path('card/apps/wiiflow')
menu = (base / 'boot.dol').read_bytes()
if len(point) != 65 or point not in menu or b'sd:/wiiflow/trace.txt' in menu:
    sys.exit('Unexpected signing key or Dolphin test build.')
files = {'boot.dol', *(f'cores/{name}.core' for name in ('nes','snes','gba','n64'))}
if {p.relative_to(base).as_posix() for p in base.rglob('*') if p.is_file()} != files:
    sys.exit('Missing or unexpected build outputs.')
for name, digest in [('games.dol','bb5fc511d8b1b5b51a288dbc999b924de3a981d27b2b02e60ca7bf9aca84273b'),
                     ('wii-game-starter.bin','b4ffd958d70a0a48822f52b1627c36bb5e526b2e06bcfda6e76435272eef4df8')]:
    data = (updates / '28' / name).read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        sys.exit('Unexpected baseline file: ' + name)
    target = base / ('bins/ext_booter.bin' if name.endswith('.bin') else name)
    target.parent.mkdir(exist_ok=True)
    target.write_bytes(data)

with tempfile.TemporaryDirectory() as tmp:
    secret = Path(tmp) / 'key.pem'
    public = Path(tmp) / 'public.pem'
    der = base64.b64decode(os.environ.pop('SIGNING_DER').strip(), validate=True)
    subprocess.run(['openssl','pkey','-inform','DER','-out',secret],input=der,check=True)
    pub = subprocess.check_output(['openssl','pkey','-in',secret,'-pubout','-outform','DER'])
    if not pub.endswith(point):
        sys.exit('Menu and signing key do not match.')
    subprocess.run(['openssl','pkey','-in',secret,'-pubout','-out',public],check=True)
    news = 'Retry missing covers with Settings, Covers, Look again now' if number == '29' else 'Afterglow menu update ' + number
    subprocess.run([sys.executable,here/'make-release.py','card',number,secret,dest,
                    '--needs','29','--news',news],check=True)
    text = (dest/'afterglow.txt').read_bytes()
    body, sig = text.rsplit(b'sign ',1)
    signature = Path(tmp) / 'signature'
    signature.write_bytes(base64.b64decode(sig.strip(),validate=True))
    subprocess.run(['openssl','dgst','-sha256','-verify',public,'-signature',signature],input=body,check=True)
    if body.count(b'\nfile ') != 7:
        sys.exit('Expected seven file entries.')
    (dest/'afterglow.txt').replace(manifest)
print('Verified update', number)
