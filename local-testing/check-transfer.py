"""Test the PC updater against an in-memory Wii. No external connections."""
import socket
import threading
from tempfile import TemporaryDirectory
from install29 import *

def run(old, new, backup, corrupt=False):
    files={PATHS[n]:d for n,d in old.items()}
    hashes={ver:{n:digest(d) for n,d in data.items()} for ver,data in [('28',old),('29',new)]}
    if corrupt:
        files[PATHS[NAMES[-1]]]=b'custom'
    writes=[]
    pc,wii=socket.socketpair()
    def receive():
        with wii, wii.makefile('rb') as stream:
            for raw in stream:
                parts=raw.decode().strip().split()
                reply=b'OK\n'
                if parts[0]=='HELLO':
                    reply=b'OK Afterglow 1\n'
                elif parts[0]=='CODE':
                    assert parts[1]=='123456'
                elif parts[0]=='GET':
                    data=files[parts[1]]
                    reply=f'OK {len(data)} {zlib.crc32(data):08x}\n'.encode()+data
                elif parts[0]=='PUT':
                    data=stream.read(int(parts[1]))
                    assert int(parts[2],16)==zlib.crc32(data)
                    files[parts[3]]=data
                    writes.append(parts[3])
                elif parts[0] not in ['BYE','NOTE']:
                    raise AssertionError(parts)
                wii.sendall(reply)
                if parts[0]=='BYE': return
    t=threading.Thread(target=receive)
    t.start()
    try:
        with pc:
            pc.settimeout(10)
            transfer(pc,'123456',new,hashes,backup)
    except RuntimeError as e:
        if not corrupt or 'Unrecognized' not in str(e):
            raise
    t.join()
    if corrupt:
        assert not writes
    else:
        assert writes==list(PATHS.values())
        assert all(files[PATHS[n]]==new[n] and (backup/n).read_bytes()==old[n] for n in NAMES)

with TemporaryDirectory() as td:
    folder=Path(td)
    def image(version):
        return {n:(ROOT/version/n).read_bytes() if (ROOT/version/n).is_file()
                else (version+n).encode()*20000 for n in NAMES}
    run(image('28'),image('29'),folder/'original')
    run(image('28'),image('29'),folder/'custom',True)
    print('PASS: backup, menu last, read-back and refusal of unknown files')
