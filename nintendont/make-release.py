#!/usr/bin/env python3
"""Makes the files of a GitHub release that the Updates page can load.

    make.py <card folder> <number> <key.pem> <out folder> --news "One line" [--news ...]
            [--needs 21] --keep-out <the private cover_melee.png>

The card folder holds the programs as they lie on the SD card (apps/wiiflow/boot.dol and so on). Files that are missing there are
left out. A core that contains Snes9x is refused. Build the menu for a release with
nintendont/start-menu-data/cover_melee.png of the repository, all from the sources that the repository holds. The result is one file per program and afterglow.txt, the signed list. Upload all of
them to a release with the tag update-<number>. The key is made once with
    openssl ecparam -name prime256v1 -genkey -noout -out key.pem
and its public half goes into up_github_key.h. Never put key.pem into the repository.
GPL v2 or later."""
import argparse, base64, hashlib, pathlib, re, shutil, subprocess, sys

# path on the card: name in the release. The menu itself comes last. New files at any place but the last.
FILES = {
    'apps/wiiflow/cores/nes.core': 'nes.core',
    'apps/wiiflow/cores/snes.core': 'snes.core',
    'apps/wiiflow/cores/gba.core': 'gba.core',
    'apps/wiiflow/cores/n64.core': 'n64.core',
    'apps/wiiflow/bins/ext_booter.bin': 'wii-game-starter.bin',
    'apps/nintendont/boot.dol': 'nintendont.dol',
    'apps/nintendont slippi/boot.dol': 'nintendont-slippi.dol',
    'menu_apps/Wi-Fi/boot.dol': 'spare-wi-fi.dol',
    'menu_apps/Updates/boot.dol': 'spare-updates.dol',
    'apps/Updates/boot.dol': 'spare-updates.dol',
    'menu_apps/Afterglow AI/boot.dol': 'spare-afterglow-ai.dol',
    'menu_apps/Create a Mii/boot.dol': 'create-a-mii.dol',
    'wiiflow/sounds/music.agband': 'music.agband',
    'apps/wiiflow/games.dol': 'games.dol',
    'apps/wiiflow/boot.dol': 'start-menu.dol',
}
# Snes9x may not be handed out together with GPL programs; Afterglow's own SNES engine may. This text is in every Snes9x.
SNES9X = b'#!s9xsnp'

def main():
    p = argparse.ArgumentParser()
    p.add_argument('card', type=pathlib.Path); p.add_argument('number'); p.add_argument('key'); p.add_argument('out', type=pathlib.Path)
    p.add_argument('--news', action='append', default=[]); p.add_argument('--needs', default='21')
    p.add_argument('--keep-out', action='append', type=pathlib.Path, required=True, help='a picture that must not be inside, such as the real cover_melee.png')
    a = p.parse_args()
    if a.out.exists() and any(a.out.iterdir()):
        sys.exit(f'{a.out} is not empty')
    a.out.mkdir(parents=True, exist_ok=True)
    for v in (a.number, a.needs):
        if not re.fullmatch(r'\d{1,4}(\.\d{1,2})?', v): sys.exit(f'not a number: {v}')
    if not 1 <= len(a.news) <= 4 or any(len(n) > 60 or not n.isascii() or not n.isprintable() for n in a.news):
        sys.exit('1 to 4 lines of news, each at most 60 plain letters')
    boot = (a.card / 'apps/wiiflow/boot.dol').read_bytes()
    snes = a.card / 'apps/wiiflow/cores/snes.core'
    if b'sd:/apps/wiiflow/cores/snes.core' in boot and not snes.exists(): sys.exit('the menu was built with a SNES engine, but snes.core is missing')
    for k in a.keep_out:
        if k.read_bytes() in boot: sys.exit(f'{k} is inside the menu; build it with the drawn placeholder')
    says = set(re.findall(rb'AFTERGLOW_UPDATE=([0-9.]+);', boot))
    if says != {a.number.encode()}: sys.exit(f'the menu says it is update {says}')
    text = f'AFTERGLOW 1\nupdate {a.number}\nneeds {a.needs}\n' + ''.join(f'news {n}\n' for n in a.news)
    build = None
    for path, name in FILES.items():
        f = a.card / path
        if not f.exists(): print('left out:', path); continue
        data = f.read_bytes()
        if SNES9X in data: sys.exit(f'{path} contains Snes9x, which may not be in a release; use the engine from cores/snes of Afterglow')
        if name.endswith('.core'):
            if data[:32].rstrip(b'\0') not in boot: sys.exit(f'{path} is from another build than the menu')
        to = a.out / name
        if to.exists() and to.read_bytes() != data: sys.exit(f'two different files want to be {name}')
        shutil.copyfile(f, to)
        text += f'file {len(data)} {hashlib.sha256(data).hexdigest()} {name} /{path}\n'
    sign = subprocess.run(['openssl', 'dgst', '-sha256', '-sign', a.key], input=text.encode(), capture_output=True, check=True).stdout
    (a.out / 'afterglow.txt').write_text(text + 'sign ' + base64.b64encode(sign).decode() + '\n', newline='\n')
    print(text)

main()
