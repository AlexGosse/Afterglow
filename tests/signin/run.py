"""Sign in to Slippi Online from a PC: a PC's side in Python against the menu's own code (pages/up_signin.c).

run.py TREE: the Nintendont sources with nintendont/start-menu.patch applied. Needs gcc. The logins here are made up,
and nothing leaves this computer.
"""
import hashlib
import hmac
import json
import os
from pathlib import Path
import socket
import struct
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
P, A24 = 2**255 - 19, 121665


def x25519(k, u):
    k = bytearray(k); k[0] &= 248; k[31] = k[31] & 127 | 64
    k, x1 = int.from_bytes(k, 'little'), int.from_bytes(u, 'little') & (1 << 255) - 1
    x2, z2, x3, z3, swap = 1, 0, x1, 1, 0
    for t in range(254, -1, -1):
        bit = k >> t & 1
        if swap ^ bit: x2, x3, z2, z3 = x3, x2, z3, z2
        swap = bit
        a, b, c, d = x2 + z2, x2 - z2, x3 + z3, x3 - z3
        aa, bb, da, cb = a*a % P, b*b % P, d*a % P, c*b % P
        x3, z3 = (da + cb)**2 % P, x1 * (da - cb)**2 % P
        x2, e = aa * bb % P, aa - bb
        z2 = e * (aa + A24 * e) % P
    if swap: x2, z2 = x3, z3
    return (x2 * pow(z2, P - 2, P) % P).to_bytes(32, 'little')


mac = lambda key, data: hmac.new(key, data, hashlib.sha256).digest()
BASE = (9).to_bytes(32, 'little')


class Pc:
    def __init__(self, port):
        self.s = socket.create_connection(('127.0.0.1', port), 5); self.f = self.s.makefile('rb')

    def ask(self, line, data=b''):
        self.s.sendall(line.encode() + b'\n' + data)
        return self.f.readline().decode().rstrip('\n')

    def agree(self, upper=False):
        ok, promise = self.ask('LOGIN').split(' ')
        mine = os.urandom(32); pub = x25519(mine, BASE)
        ok, wii, n = self.ask('KEY ' + (pub.hex().upper() if upper else pub.hex())).split(' ')
        wii, n = bytes.fromhex(wii), bytes.fromhex(n)
        assert ok == 'OK' and hashlib.sha256(b'afterglow commit' + wii + n).hexdigest() == promise
        self.k = mac(x25519(mine, wii), b'afterglow slippi login' + pub + wii + n)
        return '%06d' % (struct.unpack('>I', mac(self.k, b'digits')[:4])[0] % 1000000)

    def send(self, data, spoil=False):
        key = b''.join(mac(self.k, b'data' + struct.pack('>I', i)) for i in range(len(data) // 32 + 1))
        c = bytes(a ^ b for a, b in zip(data, key)); tag = mac(self.k, b'tag' + c)
        if spoil: c = bytes([c[0] ^ 1]) + c[1:]
        return self.ask('ACCOUNT %d %s' % (len(c), tag.hex()), c)


def login(code='TEST#001', uid='made-up-uid-1', name='Tester', **more):
    return json.dumps({'uid': uid, 'playKey': 'not-a-real-key', 'connectCode': code, 'displayName': name, 'latestVersion': '3.5.0', **more}, indent=2).encode()


class Wii:
    def __init__(self, sim, card, **env):
        with socket.socket() as s: s.bind(('127.0.0.1', 0)); self.port = s.getsockname()[1]
        self.p = subprocess.Popen([sim, str(self.port), card], stdout=subprocess.PIPE, text=True, env={**os.environ, **env})
        assert self.p.stdout.readline() == 'ready\n'

    def shown(self): return self.p.stdout.readline().split()[1]
    def __enter__(self): return self
    def __exit__(self, *_): self.p.kill(); self.p.wait(); self.p.stdout.close()


def main():
    pages = Path(sys.argv[1]).resolve() / 'loader/pages'
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp); sim = tmp / 'sim'; (tmp / 'inc').mkdir()
        (tmp / 'inc/gctypes.h').write_text('#include <stdbool.h>\n#include <stdint.h>\n')
        subprocess.run(['gcc', '-g', '-O1', '-Wall', '-Wno-unused-parameter', '-fsanitize=address,undefined', f'-I{tmp}/inc', f'-I{pages}',
                        HERE / 'host.c', pages / 'up_signin.c', pages / 'up_crypt.c', '-o', sim], check=True)
        card = tmp / 'card'; card.mkdir(); user = card / 'slippwii/user.json'
        # the usual way, and another person after that: the first one's login is kept
        with Wii(sim, card) as w:
            pc = Pc(w.port); assert pc.ask('HELLO') == 'OK Afterglow 1 login'
            assert pc.agree() == w.shown(); assert pc.send(login()) == 'OK Tester\tTEST#001'
            assert w.p.wait(5) == 0 and user.read_bytes() == login()
        second = login('ÄB#2'.replace('Ä', 'A'), 'made-up-uid-2', 'Zoë "Z" \\ 1')
        with Wii(sim, card) as w:
            pc = Pc(w.port); assert pc.agree(True) == w.shown(); assert pc.send(second) == 'OK Zo? "Z" \\ 1\tAB#2'
            assert w.p.wait(5) == 0 and user.read_bytes() == second
        assert (card / 'slippwii/accounts/TEST-001.json').read_bytes() == login() and len(list((card / 'slippwii').rglob('*.json'))) == 2
        newer = login('AB#2', 'made-up-uid-2', 'Zo')    # the same person again: nothing to keep
        with Wii(sim, card) as w:
            pc = Pc(w.port); pc.agree(); assert pc.send(newer) == 'OK Zo\tAB#2' and user.read_bytes() == newer
        assert len(list((card / 'slippwii').rglob('*'))) == 3
        print('ok signing in')
        # everything that isn't a whole login leaves the card alone, and each connection ends there
        bad = [b'x', b'{}', login()[:-20], login(code=''), login(code='A' * 30), login(uid='u' * 80), b'[' + login() + b']', login() + b'\0',
               json.dumps({'a': json.loads(login())}).encode(), json.dumps({'uid': 'playKey', 'connectCode': 'A#1'}).encode(), b'{"uid": "a\\', b'"' * 4096]
        for data in bad:
            with Wii(sim, card) as w:
                pc = Pc(w.port); pc.agree(); assert pc.send(data) == 'ERR not a login', data[:40]
                assert pc.f.read() == b'' and user.read_bytes() == newer
        for act in (lambda p: p.send(login(), True), lambda p: p.ask('ACCOUNT 4097 ' + '0' * 64), lambda p: p.ask('ACCOUNT -1 ' + '0' * 64),
                    lambda p: p.ask('ACCOUNT 5 12'), lambda p: p.ask('KEY ' + '1' * 64)):
            with Wii(sim, card) as w:
                pc = Pc(w.port); pc.agree(); assert act(pc).startswith('ERR') and pc.f.read() == b''
        with Wii(sim, card) as w:
            for line in ('CODE 123456', 'AUTH x', 'PUT 1 0 /a', 'GET /slippwii/user.json', 'KEY ' + '1' * 64, 'ACCOUNT 1 ' + '0' * 64, 'LIST /', ''):
                pc = Pc(w.port); assert pc.ask(line) == 'ERR not allowed' and pc.f.read() == b'', line
            pc = Pc(w.port); pc.ask('LOGIN'); assert pc.ask('KEY ' + '0' * 64) == ''    # a key that gives no secret
            pc = Pc(w.port); pc.s.sendall(b'A' * 5000); pc.s.close()
        # the digits go when the PC does, and there are five tries
        with Wii(sim, card) as w:
            for i in range(5):
                pc = Pc(w.port); assert pc.agree() == w.shown(); pc.f.close(); pc.s.close(); assert w.shown() == '-'
            assert Pc(w.port).ask('LOGIN') == 'ERR locked' and Pc(w.port).ask('HELLO') == 'OK Afterglow 1 login'
        with Wii(sim, card, FULL='1') as w:
            pc = Pc(w.port); pc.agree(); assert pc.send(login('NEW#1', 'made-up-uid-3')) == 'ERR card write failed' and user.read_bytes() == newer
        assert not list(card.rglob('*.part'))
        print('ok refusals'); print('PASS')


if __name__ == '__main__':
    main()
