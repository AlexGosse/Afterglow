"""One-time PC transfer for an Afterglow 28 Wii. Intended for a trusted home network."""
from pathlib import Path
import getpass
import hashlib
import ipaddress
import json
import os
import re
import socket
import sys
import zlib

ROOT = Path(__file__).resolve().parent
NAMES = ['nes.core','snes.core','gba.core','n64.core','start-menu.dol']
PATHS = {n:'/apps/wiiflow/cores/'+n for n in NAMES[:-1]}
PATHS['start-menu.dol'] = '/apps/wiiflow/boot.dol'

def digest(data):
    return hashlib.sha256(data).hexdigest()

def request(sock, stream, line, data=b''):
    sock.sendall((line+'\n').encode('ascii'))
    if data:
        sock.sendall(data)
    reply = stream.readline(256)
    if not reply.endswith(b'\n') or reply.split()[:1] != [b'OK']:
        raise RuntimeError(reply.decode(errors='replace').strip() or 'Wii disconnected')
    return reply.decode().strip().split()[1:]

def get(sock, stream, path):
    n, crc = request(sock,stream,'GET '+path)
    if not 0 < int(n) <= 12*1024*1024:
        raise RuntimeError('Unexpected file size for '+path)
    data = stream.read(int(n))
    if len(data)!=int(n) or zlib.crc32(data)!=int(crc,16):
        raise RuntimeError('Incomplete read of '+path)
    return data

def transfer(sock, code, bundle, hashes, backup):
    with sock.makefile('rb') as stream:
        if request(sock,stream,'HELLO') != ['Afterglow','1']:
            raise RuntimeError('Not an Afterglow receiver')
        request(sock,stream,'CODE '+code)
        request(sock,stream,'NOTE Checking your current menu\tSaving a copy on your PC')
        existing = {}
        for n in NAMES:
            data = get(sock,stream,PATHS[n])
            existing[n] = digest(data)
            if existing[n] not in (hashes['28'][n], hashes['29'][n]):
                raise RuntimeError('Unrecognized file '+n+'. This installer requires the official update 28.')
            if existing[n] == hashes['28'][n]:
                backup.mkdir(exist_ok=True,parents=True)
                target = backup/n
                if not target.exists():
                    with target.open('xb') as f:
                        f.write(data)
                        f.flush()
                        os.fsync(f.fileno())
        if existing != hashes['29']:
            for n in NAMES:
                if digest((backup/n).read_bytes()) != hashes['28'][n]:
                    raise RuntimeError('Cannot verify update 28 backup. Stopping.')
            print('Update 28 backup verified at',backup)
        request(sock,stream,'NOTE Installing update 29\tKeep your Wii and PC on')
        for n in NAMES:
            if existing[n] == hashes['29'][n]:
                continue
            print('Installing and checking',n,flush=True)
            data=bundle[n]
            request(sock,stream,f'PUT {len(data)} {zlib.crc32(data):08x} {PATHS[n]}',data)
            if get(sock,stream,PATHS[n]) != data:
                raise RuntimeError('Read-back failed for '+n)
        request(sock,stream,'BYE')

def main():
    hashes=json.loads((ROOT/'verified.json').read_text())
    bundle={n:(ROOT/'29'/n).read_bytes() for n in NAMES}
    if {n:digest(d) for n,d in bundle.items()} != hashes['29']:
        raise RuntimeError('Installer files changed. No connection attempted.')
    print('Afterglow 28 to 29 | Use only on a trusted home network.')
    print('On the Wii, open Settings > Updates > Get an update from a PC.')
    ip=ipaddress.IPv4Address(input('Wii address shown on the TV: ').strip())
    if not any(ip in ipaddress.ip_network(block) for block in ['10.0.0.0/8','172.16.0.0/12','192.168.0.0/16']):
        raise ValueError('Expected a home network address.')
    code=getpass.getpass('Six digits from the TV (hidden as you type): ').replace(' ','')
    if not re.fullmatch('[0-9]{6}',code):
        raise ValueError('Expected six digits.')
    with socket.create_connection((str(ip),4500),timeout=60) as sock:
        transfer(sock,code,bundle,hashes,ROOT/'Backup-28')
    print('DONE. Restart the Wii. Open Settings > Covers > Look again now.')

if __name__=='__main__':
    try:
        main()
    except (Exception, KeyboardInterrupt) as exc:
        print('NOT DONE:',exc)
        print('Keep the Wii on. Check Wi-Fi and run this again before restarting.')
        sys.exit(1)
