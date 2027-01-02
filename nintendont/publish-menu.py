"""Package the Wii menu artifact in a checkout of the updates branch."""
import base64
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
files = {'wiiflow/boot.dol', 'wiiflow/games.dol', 'wiiflow/bins/ext_booter.bin', 'nintendont/boot.dol',
         'wiiflow/bins/slippi-online.dol',
         *(f'wiiflow/cores/{name}.core' for name in ('nes','snes','gba','n64'))}
if {p.relative_to('card/apps').as_posix() for p in Path('card').rglob('*') if p.is_file()} != files:
    sys.exit('Missing or unexpected build outputs.')
games = (base / 'games.dol').read_bytes()
if not 1000000 < len(games) < 12000000 or b'RSBE01' not in games:
    sys.exit('Unexpected games menu.')
starter = (base / 'bins/ext_booter.bin').read_bytes()
if not 200000 <= len(starter) <= 524288 or b'WiiFlow External Booter' not in starter:
    sys.exit('Unexpected Wii game starter.')
gamecube = Path('card/apps/nintendont/boot.dol').read_bytes()
if not 1000000 < len(gamecube) < 4000000 or b'Nintendont' not in gamecube:
    sys.exit('Unexpected GameCube game starter.')
online = (base / 'bins/slippi-online.dol').read_bytes()
if not 1000000 < len(online) < 4000000 or b'afterglow=' not in online or b'SlippWii-v' not in online:
    sys.exit('Unexpected Slippi Online.')
# Its source has Slippi's own files in the same repository. None of them may be in what Afterglow hands out.
if b'\x00\xd0\xc0\xde\x00\xd0\xc0\xde' in online:
    sys.exit('Slippi\'s codes are inside Slippi Online.')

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
    if body.count(b'\nfile ') != 9:
        sys.exit('Expected nine file entries.')
    (dest/'afterglow.txt').replace(manifest)
print('Verified update', number)
