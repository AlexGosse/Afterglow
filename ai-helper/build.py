"""Builds the parts of Afterglow. Runs only the compiler, with fixed options: nothing in the source folder can start a program."""
import hashlib, json, os, pathlib, re, struct, subprocess, sys
from concurrent.futures import ThreadPoolExecutor

HERE = pathlib.Path(__file__).resolve().parent
TOP = HERE.parent
EXE = '.exe' if os.name == 'nt' else ''
MACH = '-DGEKKO -mrvl -mcpu=750 -meabi -mhard-float'.split()
QUIET = {'creationflags': 0x08000000} if os.name == 'nt' else {}

SOUND = ['sound.c', 'agsound.c', 'agband.c', 'effects.S']
PAGE = dict(sounds='pages', cflags=['-O2', '-Wall'], inc=[], data=[], ldflags=[], libdirs=['games/portlibs/lib'])
PARTS = {
    'home': dict(name='Home screen', path='/apps/wiiflow/boot.dol', limit=6 << 20,
                 src=['home/loader/source', 'home/loader/pages', 'home/loader/bearssl', 'home/loader/source/unzip', 'home/common/config', 'home/fatfs', 'home/fatfs/option'],
                 only={'home/fatfs': ['ff.c', 'ff_utf8.c'], 'home/fatfs/option': ['ccsbcs.c']},
                 data=['home/loader/data'], headers=True,
                 quote=['home/loader/include', 'home/loader/bearssl', 'home/fatfs'], inc=['home/loader/extlibs/include', 'home/loader/include'],
                 cflags=['-O3', '-std=gnu89', '-Wno-format-truncation', '-Wall', '-DNIN_GIT_VERSION="afterglow"', '-DDEBUG', '-DDEBUG_MODULE_PATCH', '-DARCH_IS_BIG_ENDIAN', '-DWPAD_MAX_DEVICES=WPAD_MAX_WIIMOTES', '-DHW_IPC_PPCBASE=0xCD000000'],
                 aflags=['-mregnames', '-D_LANGUAGE_ASSEMBLY'],
                 ldflags=['-Wl,-wrap,wiiuse_register,-wrap,kprintf,-wrap,_malloc_r,-wrap,_memalign_r,-wrap,_realloc_r,-wrap,_free_r,-wrap,_calloc_r,-wrap,_cpu_context_switch,-wrap,CONF_SaveChanges'], libdirs=['home/loader/extlibs/lib'],
                 cores=['nes', 'snes', 'gba', 'n64'],
                 libs='-lfreetype -lpngu -lpng -lz -lwiiuse -lwiidrc -lwupc -lbte -logc -ldi -lm'),
    'games': dict(name='Games list', path='/apps/wiiflow/games.dol', limit=6 << 20,
                  src=['games/source'] + ['games/source/' + d for d in 'booter banner channel cheats config devicemounter fileOps gc gecko gui hw homebrew libwbfs list loader memory menu music network plugin sicksaxis-wrapper unzip wstringEx'.split()],
                  data=['games/data', 'games/data/images', 'games/data/help', 'games/data/sounds', 'games/data/effects'], headers=False,
                  inc=['games/source', 'games/portlibs/include'],
                  cflags='-O2 -Wall -Wno-multichar -Wno-address-of-packed-member -Wextra -Wno-array-bounds -Wno-stringop-overflow -Wno-stringop-overread -D_GNU_SOURCE -DHAVE_CONFIG_H -DAGSOUND_ASND'.split(),
                  cxxflags=['-std=c++20'], cxx=True,
                  ldflags=['-Wl,--section-start,.init=0x80620000,-wrap,_cpu_context_switch,-wrap,malloc,-wrap,free,-wrap,memalign,-wrap,calloc,-wrap,realloc,-wrap,malloc_usable_size,-wrap,wiiuse_register'],
                  libdirs=['games/portlibs/lib', 'games/source/libwolfssl'],
                  libs='-lwolfssl -lcustomfat -lcustomntfs -lcustomext2fs -lpng -lturbojpeg -lm -lz -lwiiuse -lbte -lwupc -lwiidrc -lsicksaxis -lasnd -lmad -lvorbisidec -logg -lfreetype -lbz2 -logc'),
    'wifi': dict(PAGE, name='Wi-Fi page', path='/menu_apps/Wi-Fi/boot.dol', limit=4 << 20, src=['pages'],
                 only={'pages': ['main.c', 'ui.c', 'look.c', 'ini.c', 'net.c', 'mem.c'] + SOUND}, inc=['games/portlibs/include'],
                 libs='-lcustomfat -lwiiuse -lbte -logc -lm'),
    'ai': dict(PAGE, name='Afterglow AI', path='/menu_apps/Afterglow AI/boot.dol', limit=4 << 20, src=['pages', 'pages/ai'],
               only={'pages': ['look.c', 'mem.c', 'undo.c', 'start.c'] + SOUND}, inc=['games/portlibs/include'], libs='-lcustomfat -lwiiuse -lbte -logc -lm'),
}
# The emulators' engines come out of the same build as the home screen and only fit that one, so they always go to the Wii together
# with it. They have no name of their own on the screens.
CORES = {c: dict(name='', path=f'/apps/wiiflow/cores/{c}.core', limit=6 << 20) for c in PARTS['home']['cores']}
FILES = {**CORES, **PARTS}
# built for a release only: these stay as they are, so that there is always a way to undo a change or to load an update
FIXED = {
    'updates': dict(PAGE, name='Updates page', path='/menu_apps/Updates/boot.dol', limit=4 << 20, src=['pages', 'pages/ai', 'pages/updates'],
                    only={'pages': ['look.c', 'mem.c', 'undo.c', 'start.c'] + SOUND, 'pages/ai': ['crypt.c']}, inc=['games/portlibs/include'],
                    libs='-lcustomfat -lwiiuse -lbte -logc -lm'),
    'update': dict(PAGE, name='Update screen', path='/menu_apps/Update from PC/boot.dol', limit=4 << 20, src=['pages', 'pages/update'],
                   only={'pages': ['ui.c', 'look.c', 'mem.c'] + SOUND}, inc=['games/portlibs/include'], libs='-lcustomfat -lwiiuse -lbte -logc -lm'),
}
# one original, several copies: change it in shared/ and every page gets it
SHARED = {'shared/sky.h': ['home/loader/include/sky.h', 'games/source/menu/sky.h'],
          'shared/waves.h': ['pages/waves.h'],
          'shared/pipes.h': ['pages/pipes.h', 'home/loader/include/pipes.h', 'games/source/menu/pipes.h'],
          'shared/calm.h': ['pages/calm.h', 'home/loader/include/calm.h', 'games/source/menu/calm.h']}


class BuildError(Exception):
    pass


class Tools:
    def __init__(self, root=None):
        root = pathlib.Path(root or os.environ.get('DEVKITPRO') or TOP / 'tools')
        self.bin = root / 'devkitPPC' / 'bin'
        self.ogc = root / 'libogc'
        if not (self.bin / ('powerpc-eabi-gcc' + EXE)).exists():
            raise BuildError('The compiler is missing from the folder "tools".')

    def exe(self, name):
        return str(self.bin / ('powerpc-eabi-' + name + EXE))


def share(src):
    for one, copies in SHARED.items():
        d = (src / one).read_bytes()
        for c in copies:
            if not (src / c).exists() or (src / c).read_bytes() != d:
                (src / c).write_bytes(d)


def bin2s(path):
    """the same names that devkitPro's bin2s gives"""
    n = re.sub(r'[^A-Za-z0-9_]', '_', path.name)
    if n[0].isdigit():
        n = '_' + n
    size = path.stat().st_size
    asm = (f'.section .rodata.{n},"a"\n.balign 32\n.global {n}\n{n}:\n.incbin "{path.as_posix()}"\n.global {n}_end\n{n}_end:\n.byte 0\n.balign 4\n'
           f'.global {n}_size\n{n}_size: .long {size}\n')
    head = (f'#pragma once\n#include <stddef.h>\n#include <stdint.h>\nextern const uint8_t {n}[];\nextern const uint8_t {n}_end[];\n'
            f'#if __cplusplus >= 201103L\nstatic constexpr size_t {n}_size={size};\n#else\nstatic const size_t {n}_size={size};\n#endif\n')
    return asm, head


def elf2dol(elf):
    if elf[:6] != b'\x7fELF\x01\x02':
        raise BuildError('not a program for the Wii')
    entry, phoff = struct.unpack('>II', elf[24:32])
    phsize, phnum = struct.unpack('>HH', elf[42:46])
    text, data, bss = [], [], []
    for i in range(phnum):
        kind, off, va, pa, fsz, msz, flags, _ = struct.unpack('>8I', elf[phoff + i * phsize:phoff + i * phsize + 32])
        if kind != 1 or not msz:
            continue
        if fsz:
            (text if flags & 1 else data).append((pa or va, elf[off:off + fsz]))
        if msz > fsz:
            bss.append((va + fsz, va + msz))
    if len(text) > 7 or len(data) > 11:
        raise BuildError('too many sections')
    head = [0] * 64
    out, at = b'', 0x100
    for first, parts in ((0, text), (7, data)):
        for i, (addr, d) in enumerate(parts):
            d += bytes(-len(d) % 32)
            head[first + i], head[18 + first + i], head[36 + first + i] = at + len(out), addr, len(d)
            out += d
    if bss:
        head[54], head[55] = min(b[0] for b in bss), max(b[1] for b in bss) - min(b[0] for b in bss)
    head[56] = entry
    return struct.pack('>64I', *head) + out


def without(elf, drop):
    """The program without the sections that go into files of their own, and those sections."""
    shoff, = struct.unpack('>I', elf[32:36])
    size, count, names = struct.unpack('>HHH', elf[46:52])
    sec = [struct.unpack('>10I', elf[shoff + i * size:shoff + i * size + 40]) for i in range(count)]
    at = sec[names][4]
    found = {elf[at + s[0]:elf.index(b'\0', at + s[0])].decode(): s for s in sec}
    phoff, = struct.unpack('>I', elf[28:32])
    phsize, phnum = struct.unpack('>HH', elf[42:46])
    new, out = bytearray(elf), {}
    for n in drop:
        s = found['.core.' + n]
        out[n] = elf[s[4]:s[4] + s[5]]
        gone = 0
        for i in range(phnum):
            o = phoff + i * phsize
            if struct.unpack('>3I', elf[o:o + 12]) == (1, s[4], s[3]):
                if struct.unpack('>I', elf[o + 16:o + 20])[0] != s[5]:
                    raise BuildError(f'The {n} engine shares its place with something else.')
                new[o:o + 4] = bytes(4)
                gone += 1
        if gone != 1:
            raise BuildError(f'The {n} engine was not found in the program.')
    return bytes(new), out


def _short(text, src):
    text = text.replace(str(src) + os.sep, '').replace(src.as_posix() + '/', '')
    lines = [l for l in text.splitlines() if re.search(r'error|undefined|cannot find', l)] or text.splitlines()
    return '\n'.join(list(dict.fromkeys(lines))[:25])


def build(part, src, work, tools, say=lambda s: None):
    """Returns the finished files, {name in FILES: bytes}. Only what changed since the last time is compiled again."""
    p, src, work = {**PARTS, **FIXED}[part], pathlib.Path(src).resolve(), pathlib.Path(work).resolve() / part
    work.mkdir(parents=True, exist_ok=True)
    share(src)
    if part == 'games':
        ios = src / 'games/source/loader/alt_ios_gen.h'
        if not ios.exists():
            ios.write_text('#define DOL_MAIN_IOS 249\n')
    inc = [x for d in p.get('quote', []) for x in ('-iquote', str(src / d))] + ['-I' + str(src / d) for d in p['inc']] + \
          ['-I' + str(work), '-I' + str(tools.ogc / 'include')]
    env = dict(os.environ, PATH=str(tools.bin) + os.pathsep + os.environ.get('PATH', ''), LC_ALL='C')
    for k in ('CPATH', 'C_INCLUDE_PATH', 'CPLUS_INCLUDE_PATH', 'LIBRARY_PATH', 'GCC_EXEC_PREFIX', 'COMPILER_PATH'):
        env.pop(k, None)
    jobs = []
    for d in p['data']:
        for f in sorted((src / d).iterdir()):
            if f.suffix in ('.png', '.jpg', '.ogg', '.wav', '.bin', '.txt', '.zip'):
                asm, head = bin2s(f)
                name = re.sub(r'[^A-Za-z0-9]', '_', f.name)
                s = work / (name + '.data.s')
                if not s.exists() or s.read_text() != asm:
                    s.write_text(asm)
                if p.get('headers') and (not (work / (name + '.h')).exists() or (work / (name + '.h')).read_text() != head):
                    (work / (name + '.h')).write_text(head)
                jobs.append((s, work / (name + '.data.o'), 's', [f]))
    for d in p['src']:
        for f in sorted((src / d).iterdir()):
            if f.suffix in ('.c', '.cpp', '.s', '.S') and f.name in p.get('only', {}).get(d, [f.name]):
                jobs.append((f, work / (re.sub(r'[^A-Za-z0-9]', '_', d) + '__' + f.name + '.o'), {'.c': 'c', '.cpp': 'cpp'}.get(f.suffix, 'S'), []))
    jobs.append((HERE / 'heap.c', work / 'heap.o', 'c', []))
    if p.get('cores'):
        jobs.append((src / 'home/cores/pure.c', work / 'pure.o', 'c', []))
    cores = p.get('cores', [])
    objects = [src / 'home/cores' / (c + '.o') for c in cores]
    p = dict(p, cflags=p['cflags'] + ['-DHAVE_' + c for c in cores])
    base = {'c': ['gcc'] + p['cflags'], 'cpp': ['g++'] + p['cflags'] + p.get('cxxflags', []), 's': ['gcc'],
            'S': ['gcc', '-x', 'assembler-with-cpp'] + p.get('aflags', []) + (['-Xassembler', '-I', '-Xassembler', str(src / p['sounds'])] if 'sounds' in p else [])}
    notes = work / 'state.json'
    try:
        old = json.loads(notes.read_text())
    except (OSError, ValueError):
        old = {}
    new = {}
    seen = {}

    def mark(f):
        if f not in seen:
            try:
                seen[f] = hashlib.sha256(pathlib.Path(f).read_bytes()).hexdigest()
            except OSError:
                seen[f] = '-'
        return seen[f]

    def one(job):
        f, o, kind, extra = job
        cmd = [tools.exe(base[kind][0])] + base[kind][1:] + extraflags.get(f.name, []) + MACH + inc + ['-MMD', '-MF', str(o) + '.d', '-c', str(f), '-o', str(o)]
        have = old.get(o.name)
        if have and have['cmd'] == cmd and o.exists() and all(mark(k) == v for k, v in have['files'].items()):
            new[o.name] = have
            return None
        r = subprocess.run(cmd, cwd=work, env=env, capture_output=True, text=True, errors='replace', stdin=subprocess.DEVNULL, **QUIET)
        if r.returncode:
            return _short(r.stderr, src)
        if kind == 's':  # plain data has no list of headers
            new[o.name] = dict(cmd=cmd, files={str(n): mark(str(n)) for n in [f] + extra})
            return None
        dep = pathlib.Path(str(o) + '.d').read_text(errors='replace').replace('\\\n', ' ').split(':', 2 if re.match(r'^[A-Za-z]:[\\/]', str(o)) else 1)[-1]
        names = [n.replace('\\ ', ' ') for n in re.findall(r'(?:\\ |[^\s])+', dep)]
        new[o.name] = dict(cmd=cmd, files={n: mark(n if os.path.isabs(n) else str(work / n)) for n in names + [str(e) for e in extra] if os.path.isabs(n)})
        return None

    extraflags = {}
    if cores:
        # Says which engines fit. It comes from what goes into the program, so the same sources give the same files again.
        jobs, last = [j for j in jobs if j[0].name != 'engine.c'], [j for j in jobs if j[0].name == 'engine.c']
        extraflags['engine.c'] = ['-DCORE_BUILD="later"']
    say(f'Building the {p["name"]}...')
    # headers that a file did not see before (a new file earlier in the search path) are rare; a clean build covers them
    with ThreadPoolExecutor(max(1, min(12, os.cpu_count() or 2))) as pool:
        bad = [e for e in pool.map(one, jobs) if e]
    if cores and not bad:
        # what was read, not the objects: those hold the names of folders
        parts = [(o.name, sorted(mark(str(x)) for x in extra) if kind == 's' else sorted(new[o.name]['files'].values()), base[kind][1:]) for _, o, kind, extra in jobs]
        parts += [(f.name, mark(str(f))) for f in objects + [src / 'home/cores/cores.py', last[0][0], HERE / 'build.py'] + sorted((src / 'home/loader/include').glob('*.h'))]
        sums = hashlib.sha256(json.dumps([str(x).replace(str(src), '') for x in sorted(parts, key=lambda x: x[0])]).encode())
        extraflags['engine.c'] = ['-DCORE_BUILD="' + sums.hexdigest()[:24] + '"']
        bad = [e for e in map(one, last) if e]
        jobs += last
    notes.write_text(json.dumps(new))
    if bad:
        raise BuildError('\n'.join(bad)[:6000])
    elf = work / 'program.elf'
    listing = work / 'objects.txt'
    listing.write_text('\n'.join('"' + o.as_posix() + '"' for o in [j[1] for j in jobs] + objects))
    if cores:
        script = src / 'home/cores/cores.py'
        r = subprocess.run([sys.executable, '-I', str(script), str(tools.bin.parent / 'powerpc-eabi/lib/rvl.ld'), str(work / 'cores.ld')] + cores,
                           cwd=work, capture_output=True, text=True, errors='replace', stdin=subprocess.DEVNULL, **QUIET)
        if r.returncode:
            raise BuildError('The engines could not be laid out:\n' + r.stderr[-2000:])
        p['ldflags'] = p['ldflags'] + ['-Wl,--no-check-sections', '-T', str(work / 'cores.ld')]
    cmd = [tools.exe('g++' if p.get('cxx') else 'gcc')] + MACH + p['ldflags'] + ['-Wl,-wrap,_sbrk_r', '@' + str(listing)] + ['-L' + str(src / d) for d in p['libdirs']] + \
          ['-L' + str(tools.ogc / 'lib' / 'wii')] + p['libs'].split() + ['-o', str(elf)]
    r = subprocess.run(cmd, cwd=work, env=env, capture_output=True, text=True, errors='replace', stdin=subprocess.DEVNULL, **QUIET)
    if r.returncode:
        raise BuildError(_short(r.stderr, src))
    rest, out = without(elf.read_bytes(), cores)
    out[part] = elf2dol(rest)
    for k, d in out.items():
        if len(d) > p['limit']:
            raise BuildError(f'The {p["name"] if k == part else k + " engine"} is {len(d)} bytes; at most {p["limit"]} fit.')
    return out


if __name__ == '__main__':
    src, work = sys.argv[1:3]
    for part in sys.argv[3:] or PARTS:
        import time
        t = time.time()
        for k, d in build(part, src, work, Tools(), print).items():
            pathlib.Path(work, pathlib.PurePath(FILES[k]['path']).name if k in CORES else k + '.dol').write_bytes(d)
            print(k, len(d), f'{time.time() - t:.1f}s')
