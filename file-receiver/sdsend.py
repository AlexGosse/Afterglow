"""PC side of the SD card receiver. Usage: from sdsend import Wii; w=Wii(ip, token); w.put(local, '/path')"""
import socket, time, zlib
class Wii:
    def __init__(s, ip, token, port=4500, timeout=60): s.a=(ip,port); s.t=token; s.to=timeout; s.k=None
    def _open(s):
        if s.k: return
        s.k=socket.create_connection(s.a,s.to); s.f=s.k.makefile('rb'); s.k.sendall(b'AUTH '+s.t.encode()+b'\n'); s._ok()
    def close(s):
        if s.k: s.f.close(); s.k.close(); s.k=None
    def _ok(s):
        l=s.f.readline()
        if not l.endswith(b'\n'): raise ConnectionError('link dropped')
        l=l.decode('utf-8','replace').rstrip()
        if l.startswith('ERR'): raise RuntimeError(l)
        return l
    def _try(s, fn, tries=6):
        for i in range(tries):
            try: s._open(); return fn()
            except OSError:
                s.close()
                if i==tries-1: raise
                time.sleep(min(60, 3*2**i))
    def crc(s, path):
        def f(): s.k.sendall(f'CRC {path}\n'.encode()); return s._ok()
        try: _,n,c=s._try(f).split(); return int(n),int(c,16)
        except RuntimeError: return None
    def get(s, path, local):
        def f():
            s.k.sendall(f'GET {path}\n'.encode()); _,n,c=s._ok().split(); d=s.f.read(int(n))
            if len(d)!=int(n): raise ConnectionError('link dropped')
            if zlib.crc32(d)!=int(c,16): raise ConnectionError('data damaged on the way')
            return d
        d=s._try(f); open(local,'wb').write(d); return len(d)
    def put(s, local, path):
        d=open(local,'rb').read(); want=(len(d),zlib.crc32(d))
        if s.crc(path)==want: return 'same'
        def f():
            s.k.sendall(f'PUT {want[0]} {want[1]:08x} {path}\n'.encode()); s.k.sendall(d); return s._ok()
        s._try(f)
        if s.crc(path)!=want: raise RuntimeError('check failed: '+path)
        return 'sent'
    def cmd(s, line):
        s._open(); s.k.sendall((line+'\n').encode()); out=[]
        while True:
            l=s._ok()
            if l.startswith('OK'): return out
            out.append(l)
