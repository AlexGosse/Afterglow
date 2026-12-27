"""Afterglow AI, the part on the computer. The Wii sends wishes; Claude Code or Codex, signed in with the person's own
account and unchanged, edits the sources; this program builds them and hands the result to the Wii.
Uses only Python's own library. GPL v2 or later."""
import base64, hashlib, hmac, html, http.server, ipaddress, json, os, pathlib, queue, re, secrets, shutil, socket
import socketserver, subprocess, sys, threading, time, unicodedata, webbrowser, zipfile

import build, qr
from crypt import x25519

HERE = pathlib.Path(__file__).resolve().parent
TOP = HERE.parent
DATA = pathlib.Path(os.environ.get('AFTERGLOW_DATA') or TOP / 'data')
SRC = pathlib.Path(os.environ.get('AFTERGLOW_SRC') or TOP / 'afterglow')
FIND, WEB = 4510, 4512
WIN = os.name == 'nt'
NAMES = {'claude': 'Claude Code', 'codex': 'Codex'}
MISSING, OUT, IN, WAITING = 0, 1, 2, 3
IDLE, WORKING, READY = 0, 1, 2
TEXT = {'.c', '.h', '.cpp', '.hpp', '.s', '.S', '.txt'}
KEEP_OUT = {'games/portlibs', 'home/loader/extlibs', 'games/source/libwolfssl'}
# what the assistants may change: how things look and what they say. Everything else stays, above all what starts games and what undoes changes
OPEN = re.compile(r'shared/[^/]+|home/loader/source/(quickmenu|shelf)\.c|home/loader/include/home_art\.h|home/loader/pages/wifi_ui\.[ch]|'
                  r'games/source/(menu|gui)/.+')
# a new line with one of these would reach the Wii's internal memory, the power-on files or Melee's settings
DANGER = re.compile(r'ISFS_(Write|Delete|Create|Rename|SetAttr|Format)|\bES_(Add|Delete|Import|Install|Set)|\bNAND_|/dev/(flash|boot2|fs)|'
                    r'bootmii|/shared[12]|/title/|/ticket/|/import/|slippi_nincfg|slippwii|NIN_LCANCEL|nintendont slippi|\bsystem\s*\(', re.I)


def quiet(**k):
    if WIN:
        k['creationflags'] = k.get('creationflags', 0) | 0x08000000
    return k


def plain(s, most=None):
    """What the Wii's letters can show."""
    s = re.sub(r'```.*?```', '', s, flags=re.S)
    s = re.sub(r'\[([^\]]+)\]\([^)]+\)', r'\1', s)
    s = re.sub(r'^\s*#+\s*|\*\*|__|`', '', s, flags=re.M)
    s = re.sub(r'^\s*[*•]\s+', '- ', s, flags=re.M)
    for a, b in {'’': "'", '‘': "'", '“': '"', '”': '"', '–': '-', '—': '-', '…': '...', '→': '->', '×': 'x', '\u00a0': ' ', '\t': ' '}.items():
        s = s.replace(a, b)
    s = unicodedata.normalize('NFKD', s)
    s = ''.join(c for c in s if ' ' <= c <= '~' or c == '\n')
    s = re.sub(r'\n{2,}', '\n', s).strip()
    return s if most is None or len(s) <= most else s[:most - 3].rstrip() + '...'


def digest(b):
    return hashlib.sha256(b).hexdigest()


class Store:
    def __init__(self):
        DATA.mkdir(parents=True, exist_ok=True)
        self.path = DATA / 'settings.json'
        try:
            self.d = json.loads(self.path.read_text())
        except (OSError, ValueError):
            self.d = {}
        for k, v in dict(pc_key=secrets.token_hex(16), phone_key=secrets.token_hex(16), wiis={}, tool='claude', next=1,
                         stack=[], built={}, talk={}, open=None).items():
            self.d.setdefault(k, v)
        self.save()

    def __getitem__(self, k):
        return self.d[k]

    def __setitem__(self, k, v):
        self.d[k] = v
        self.save()

    def save(self):
        t = self.path.with_suffix('.new')
        t.write_text(json.dumps(self.d, indent=1))
        if not WIN:
            os.chmod(t, 0o600)
        os.replace(t, self.path)


# ---- the assistants -------------------------------------------------------------------------------------------------
class Assistant:
    def __init__(self, name):
        self.name, self.state, self.proc, self.why = name, MISSING, None, ''

    def exe(self):
        own = os.environ.get('AFTERGLOW_' + self.name.upper())
        if own:
            return own
        home = pathlib.Path.home()
        for p in ([home / '.local/bin' / (self.name + '.exe'), pathlib.Path(os.environ.get('APPDATA', home)) / 'npm' / (self.name + '.cmd')] if WIN
                  else [home / '.local/bin' / self.name]):
            if p.exists():
                return str(p)
        return shutil.which(self.name)

    def env(self):
        """The person's own sign-in is used, never a key that happens to be set for other programs."""
        e = dict(os.environ)
        for k in list(e):
            if k.startswith(('ANTHROPIC_', 'OPENAI_', 'CODEX_API', 'CLAUDECODE', 'CLAUDE_CODE_')) and not k.startswith('CLAUDE_CODE_GIT'):
                del e[k]
        return e

    def look(self):
        x = self.exe()
        if not x:
            self.state = MISSING
            return
        try:
            r = subprocess.run([x] + (['auth', 'status'] if self.name == 'claude' else ['login', 'status']), capture_output=True, text=True,
                               errors='replace', timeout=40, env=self.env(), stdin=subprocess.DEVNULL, **quiet())
        except (OSError, subprocess.TimeoutExpired):
            self.state = OUT
            return
        said = r.stdout + r.stderr
        yes = re.search(r'"loggedIn"\s*:\s*true', said) if self.name == 'claude' else r.returncode == 0 and re.search(r'^\s*Logged in', said, re.M)
        self.state = IN if yes else WAITING if self.proc and self.proc.poll() is None else OUT

    def command(self, talk, src):
        """No shell for Claude Code; Codex works in its own sandbox, without the internet. Both get the wish through stdin."""
        x = self.exe()
        if self.name == 'claude':
            c = [x, '-p', '--output-format', 'stream-json', '--verbose', '--safe-mode', '--strict-mcp-config', '--tools', 'Read,Edit,Write,Glob,Grep',
                 '--permission-mode', 'acceptEdits', '--append-system-prompt-file', str(HERE / 'rules.md')]
            return c + (['--resume', talk] if talk else [])
        c = [x, 'exec'] + (['resume', talk] if talk else [])
        c += ['--json', '--skip-git-repo-check', '--ignore-user-config', '--ignore-rules', '--web-search', 'disabled']
        return c + (['--sandbox', 'workspace-write', '-C', str(src)] if not talk else ['-c', 'sandbox_mode="workspace-write"']) + ['-']

    @staticmethod
    def read(line):
        """One line of either program's output: (kind, text) with kind talk, say, do or bad."""
        try:
            d = json.loads(line)
        except ValueError:
            return []
        if not isinstance(d, dict):
            return []
        out, t = [], d.get('type')
        if t == 'system' and d.get('subtype') == 'init' and d.get('session_id'):
            out.append(('talk', d['session_id']))
        elif t == 'assistant':
            for c in (d.get('message') or {}).get('content') or []:
                if c.get('type') == 'text' and c.get('text', '').strip():
                    out.append(('say', c['text']))
                elif c.get('type') == 'tool_use':
                    i = c.get('input') or {}
                    f = pathlib.PurePath(str(i.get('file_path') or i.get('path') or '').replace('\\', '/')).name
                    out.append(('do', {'Read': f'Reading {f}', 'Edit': f'Changing {f}', 'Write': f'Writing {f}'}.get(c.get('name'), 'Looking through the code')))
        elif t == 'result':
            if d.get('is_error') or d.get('subtype') not in (None, 'success'):
                out.append(('bad', str(d.get('result') or d.get('subtype'))))
        elif t == 'thread.started':
            out.append(('talk', d.get('thread_id', '')))
        elif t in ('item.started', 'item.completed'):
            i = d.get('item') or {}
            if i.get('type') == 'agent_message' and t == 'item.completed':
                out.append(('say', i.get('text', '')))
            elif i.get('type') == 'file_change':
                names = [pathlib.PurePath(str(c.get('path', '')).replace('\\', '/')).name for c in i.get('changes') or []]
                out.append(('do', 'Changing ' + ', '.join(names[:3])))
            elif i.get('type') == 'command_execution' and t == 'item.started':
                out.append(('do', 'Looking through the code'))
        elif t == 'turn.failed':
            out.append(('bad', str((d.get('error') or {}).get('message') or 'It stopped.')))
        elif t == 'error':
            out.append(('do', plain(str(d.get('message', '')), 60)))
        return out


UNDO = re.compile(r'(please |can you |could you )*(undo|revert|go back|roll ?back|take (it|that|this) back|(get|bring|give me|put) (back )?the (old|last|previous) (one|version)( back)?)'
                  r'( (it|that|this|to|the|my|last|latest|previous|old|recent|ai|change|update|version|one|before|from))*( please)?[.!? ]*', re.I)


# ---- the sources ----------------------------------------------------------------------------------------------------
def tree():
    out = {}
    for p in SRC.rglob('*'):
        r = p.relative_to(SRC).as_posix()
        if p.is_file() and not p.is_symlink() and not any(r.startswith(k + '/') for k in KEEP_OUT):
            out[r] = p.read_bytes()
    return out


def put_back(old):
    """Makes the folder exactly what it was."""
    now = tree()
    for r in now:
        if r not in old:
            (SRC / r).unlink()
    for r, d in old.items():
        if now.get(r) != d:
            (SRC / r).parent.mkdir(parents=True, exist_ok=True)
            (SRC / r).write_bytes(d)


def keep(name, files):
    p = DATA / 'versions' / f'{name}.zip'
    p.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(p.with_suffix('.new'), 'w', zipfile.ZIP_DEFLATED, compresslevel=3) as z:
        for r, d in files.items():
            z.writestr(r, d)
    os.replace(p.with_suffix('.new'), p)


def kept(name):
    with zipfile.ZipFile(DATA / 'versions' / f'{name}.zip') as z:
        return {n: z.read(n) for n in z.namelist()}


def tidy(before):
    """Undoes changes to files that must stay as they are. Returns what is wrong with the rest, or ''."""
    now, back, wrong = tree(), [], []
    copies = {c for cs in build.SHARED.values() for c in cs}
    for r in set(now) | set(before):
        if now.get(r) == before.get(r):
            continue
        if r in copies or not OPEN.fullmatch(r) or (r not in before and pathlib.PurePath(r).suffix not in TEXT) or (r in before and pathlib.PurePath(r).suffix not in TEXT):
            back.append(r)
            if r in before:
                (SRC / r).write_bytes(before[r])
            else:
                (SRC / r).unlink(missing_ok=True)
            if r not in copies:
                wrong.append(f'{r} must not be changed, so it was put back.')
        elif r in now:
            old = set(before.get(r, b'').decode('utf-8', 'replace').splitlines())
            for l in now[r].decode('utf-8', 'replace').splitlines():
                if l not in old and DANGER.search(l):
                    wrong.append(f'{r}: this line is not allowed, because it could reach the Wii\'s internal memory, the power-on files or Melee: {l.strip()[:120]}')
            if re.search(rb'(#\s*include\s*["<]|\.incbin\s*")\s*(/|[A-Za-z]:|(\.\./){4})', now[r]):
                wrong.append(f'{r}: only files inside this folder may be included.')
    return '\n'.join(wrong[:12])


# ---- the work -------------------------------------------------------------------------------------------------------
class Core:
    def __init__(self, tools=None):
        self.lock = threading.RLock()
        self.news = threading.Condition(self.lock)
        self.version, self.box = 0, Store()
        self.links, self.asking = [], []          # connected Wiis; Wiis that want to log in
        self.msgs, self.next_msg = [], 1
        self.job, self.note, self.ready, self.qr = IDLE, '', None, None
        self.stop, self.proc = False, None
        self.who = {n: Assistant(n) for n in NAMES}
        self.tools = tools
        self.base = json.loads((HERE / 'base.json').read_text())
        self.setup_done = False
        self.wii_top = self.wanted = None

    # -- telling everyone
    def changed(self, *lines):
        with self.lock:
            self.version += 1
            for l in self.links:
                for x in lines:
                    l.out.put(x)
            self.news.notify_all()

    def state_line(self):
        return f'STATE\t{self.job}\t{list(NAMES).index(self.box["tool"])}\t{self.who["claude"].state}\t{self.who["codex"].state}\t{plain(self.note, 60)}'

    def tell(self, note=None, job=None):
        with self.lock:
            if note is not None:
                self.note = note
            again = self.job_lines() if job == READY and self.job != READY else []   # the Wii forgets the change while a wish is worked on
            if job is not None:
                self.job = job
            self.changed(*again, self.state_line())

    def msg_lines(self, m):
        return f'MSG\t{m["id"]}\t{m["who"]}\t' + m['text'].replace('\n', '\x0b')

    def say(self, who, text):
        text = plain(text)
        if not text:
            return
        parts = re.findall(r'(?s).{1,680}(?:\s|$)|.{1,680}', text)[:4]
        with self.lock:
            for p in parts:
                m = dict(id=self.next_msg, who=who, text=p.strip())
                self.next_msg += 1
                self.msgs = (self.msgs + [m])[-40:]
                self.changed(self.msg_lines(m))

    def all_lines(self):
        with self.lock:
            out = ['CLEAR'] + [self.msg_lines(m) for m in self.msgs] + self.job_lines()
            if self.qr:
                out.append(self.qr)
            return out + [self.state_line()]

    def job_lines(self):
        r = self.ready
        if not r:
            return []
        if r['id'] < 0:
            return [f'JOB\t-1\t{plain(r["title"], 76)}'] + [f'BACK\t{f["name"]}' for f in r['files']]
        out = [f'JOB\t{r["id"]}\t{plain(r["title"], 76)}']
        for f in r['files']:
            out.append(f'FILE\t{f["path"]}\t{len(f["data"])}\t{digest(f["data"])}\t{",".join(f["before"])}\t{f["name"]}')
        return out + [f'NEED\t{p}\t{",".join(s)}' for p, s in r['need'].items()]

    # -- versions
    def top(self):
        return self.box['stack'][-1] if self.box['stack'] else None

    def sums_now(self):
        """For each program, the versions that may be on the card if the card has what these sources stand for."""
        out = {p['path']: list(self.base['files'].get(p['path'], ['none'])) for p in build.FILES.values()}
        for s in self.box['stack']:
            for path, x in s['files'].items():
                out[path] = [x]
        return out

    def built_now(self):
        t = self.top()
        return t['built'] if t else self.box['built']

    def setup(self):
        """The first start: build everything once, so later only what a wish changes gets built and sent."""
        try:
            if not (DATA / 'versions' / '0.zip').exists():
                build.share(SRC)
                keep(0, tree())
                self.box['built'] = {}
            if not self.box['built']:
                self.box['built'] = {k: digest(d) for k, d in self.build_all(kept(0)).items()}
            self.go_on()
            self.setup_done = True
        except (build.BuildError, OSError) as e:
            self.tell('The setup on the computer failed.')
            print('SETUP FAILED:', e)

    def go_on(self):
        """After a restart: a change that waited for Install waits again. A wish that was cut off is taken back."""
        o, top = self.box['open'], self.top()['id'] if self.top() else 0
        if not o:
            put_back(kept(top))
            return self.tell('')
        put_back(kept(o['id']))
        self.offer(o['id'], o['title'], self.build_all())
        if self.ready:
            self.say('i', f'Still waiting to be installed: {o["title"]}')
        if self.wii_top == o['id']:
            self.on_card(o['id'])

    def build_all(self, _=None):
        self.tools = self.tools or build.Tools()
        out = {}
        for part in build.PARTS:
            if self.stop:
                raise InterruptedError
            out.update(build.build(part, SRC, DATA / 'work', self.tools, self.tell))
        return out

    def on_card(self, n):
        """The Wii says which change it has on top. After an undo there, the sources go back too."""
        with self.lock:
            self.wii_top = n
            ids = [s['id'] for s in self.box['stack']]
            if self.ready and self.ready['id'] == n:
                r, self.ready = self.ready, None
                self.box['open'] = None
                self.box['stack'] = self.box['stack'] + [dict(id=n, title=r['title'], files={f['path']: digest(f['data']) for f in r['files']}, built=r['built'])]
                self.say('i', 'Installed.')
                self.tell('', IDLE)
            elif (n in ids and ids[-1] != n) or (n == 0 and ids):
                if self.job == WORKING:
                    self.stop_work()
                cut = ids.index(n) + 1 if n else 0
                self.box['stack'] = self.box['stack'][:cut]
                self.ready = self.box['open'] = None
                self.put_version(n)
                self.box['talk'] = {}
                self.say('i', 'Taken back. The version from before is in use again.')
                self.tell('', IDLE)

    def put_version(self, n):
        self.wanted = n
        threading.Thread(target=self._put_version, daemon=True).start()

    def _put_version(self):
        with WORK:
            self.catch_up()

    def catch_up(self):
        n, self.wanted = self.wanted, None
        if n is not None:
            put_back(kept(n))

    def take_back(self):
        """The person asked for the version from before. The Wii does it, after they choose Install there."""
        with self.lock:
            if self.ready and self.ready['id'] > 0:
                self.job = READY
                return self.discard()
            t = self.top()
            if not t or (self.links and self.wii_top != t['id']):
                self.ready = None
                self.say('i', 'There is no change on the Wii to undo.')
                return self.tell('', IDLE)
            self.ready = dict(id=-1, title=t.get('title') or 'The last change', files=[dict(name=p['name']) for p in build.FILES.values() if p['path'] in t['files']])
            self.say('a', f'Choose Install to go back to the version from before. This change goes away: {t.get("title") or "the last one"}')
            self.tell('Ready to go back. Choose Install.', READY)

    def discard(self):
        with self.lock:
            if self.job != READY or not self.ready:
                return
            if self.ready['id'] < 0:
                self.ready = None
                self.say('i', 'The Wii stays as it is.')
                return self.tell('', IDLE)
            self.ready = self.box['open'] = None
            self.put_version(self.top()['id'] if self.top() else 0)
            self.box['talk'] = {}
            self.say('i', 'Thrown away. Nothing on the Wii was changed.')
            self.tell('', IDLE)

    # -- a wish
    def ask(self, text):
        text = plain(text, 1500)
        with self.lock:
            if not text or self.job == WORKING:
                return
            a = self.who[self.box['tool']]
            self.say('u', text)
            if self.setup_done and UNDO.fullmatch(text):    # works without an assistant, too
                return self.take_back()
            if not self.setup_done:
                return self.say('i', 'Your computer is still getting ready. Try again in a minute.')
            if a.state != IN:
                return self.say('i', f'{NAMES[a.name]} isn\'t signed in yet. Choose Account.')
            self.stop = False
            self.job = WORKING
            self.tell(f'{NAMES[a.name]} is starting...')
            threading.Thread(target=self.work, args=(a, text), daemon=True).start()

    def stop_work(self):
        self.stop = True
        p = self.proc
        if p and p.poll() is None:
            if WIN:
                subprocess.run(['taskkill', '/F', '/T', '/PID', str(p.pid)], capture_output=True, **quiet())
            else:
                p.terminate()

    def run(self, a, text):
        """One turn. Returns the last thing it said."""
        last, bad = '', ''
        talk = self.box['talk'].get(a.name)
        p = subprocess.Popen(a.command(talk, SRC), cwd=SRC, env=a.env(), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             text=True, encoding='utf-8', errors='replace', **quiet())
        self.proc = p
        if self.stop:
            self.stop_work()
        err = []
        t = threading.Thread(target=lambda: err.extend(p.stderr.readlines()[-30:]), daemon=True)
        t.start()
        timer = threading.Timer(1800, self.stop_work)
        timer.daemon = True
        timer.start()
        try:
            try:
                p.stdin.write(text)
                p.stdin.close()
            except OSError:
                pass
            for line in p.stdout:
                for kind, x in a.read(line):
                    if kind == 'talk' and x:
                        self.box['talk'] = dict(self.box['talk'], **{a.name: x})
                    elif kind == 'say':
                        last = x
                        self.tell(plain(x.split('\n')[0], 60))
                    elif kind == 'do':
                        self.tell(x + '...')
                    elif kind == 'bad':
                        bad = x
            code = p.wait()
            t.join(5)
        finally:
            timer.cancel()
            self.proc = None
        if self.stop:
            raise InterruptedError
        if code or bad:
            why = plain(bad or ''.join(err)[-300:] or 'It stopped.', 300)
            if talk and re.search(r'no (conversation|rollout|saved session|thread)|not found.*session|session.*not found', why, re.I):
                self.box['talk'] = {k: v for k, v in self.box['talk'].items() if k != a.name}   # the old conversation is gone: start a new one
                return self.run(a, text)
            raise RuntimeError(f'{NAMES[a.name]} stopped: {why}')
        return last

    def work(self, a, text):
        with WORK:
            self.catch_up()
            before = tree()
            asleep(False)
            try:
                kept_ready = self.ready
                last = self.run(a, text)
                if re.fullmatch(r'\W*UNDO\W*', last):
                    put_back(before)
                    return self.take_back()
                for turn in range(4):
                    wrong = tidy(before)
                    if tree() == before:
                        self.say('a', last or 'Nothing was changed.')
                        return self.tell('', READY if kept_ready else IDLE)
                    if not wrong:
                        try:
                            made = self.build_all()
                            break
                        except build.BuildError as e:
                            wrong = 'It does not build:\n' + str(e)
                    if turn == 3:
                        raise RuntimeError('It could not be made to work, so everything is back to how it was. Try it in other words.')
                    self.tell('Fixing a mistake...')
                    last = self.run(a, 'The helper checked your change. Fix this, then give the short closing message for the person again '
                                       '(they have not seen the earlier one and don\'t need to hear about this fix):\n\n' + wrong) or last
                self.finish(text, last, made)
            except InterruptedError:
                put_back(before)
                self.say('i', 'Stopped. Nothing was changed.')
                self.tell('', READY if self.ready else IDLE)
            except Exception as e:
                put_back(before)
                self.say('i', str(e) if isinstance(e, RuntimeError) else 'Something went wrong on the computer. Nothing was changed.')
                if not isinstance(e, RuntimeError):
                    print('PROBLEM:', repr(e))
                self.tell('', READY if self.ready else IDLE)
            finally:
                asleep(True)

    def finish(self, title, last, made):
        with self.lock:
            self.say('a', last or 'It\'s done.')
            if self.ready and self.ready['id'] > 0:
                title = self.ready['title'] + ' + ' + title
            n = self.box['next']
            self.box['next'] = n + 1
            keep(n, tree())
            self.offer(n, title, made)

    def offer(self, n, title, made):
        """Puts what changed in front of the person. Only they can install it, on the Wii."""
        with self.lock:
            old, sums = self.built_now(), self.sums_now()
            new = {k: digest(d) for k, d in made.items()}
            files = [dict(path=build.FILES[k]['path'], name=build.FILES[k]['name'], data=made[k], before=sums[build.FILES[k]['path']])
                     for k in build.FILES if k in made and new[k] != old.get(k)]   # the home screen after its engines
            if not files:
                self.ready = self.box['open'] = None
                return self.tell('', IDLE)
            sent = {f['path'] for f in files}
            self.ready = dict(id=n, title=title, files=files, built=new, need={p: s for p, s in sums.items() if p not in sent})
            self.box['open'] = dict(id=n, title=title)
            self.tell('It\'s built. Choose Install to put it on this Wii.', READY)

    # -- signing in
    def choose(self, name):
        if name in NAMES and self.job != WORKING and self.who[name].state == IN:
            self.box['tool'] = name
            self.tell('')

    def login(self, name):
        a = self.who.get(name)
        if not a or a.state == WAITING or not a.exe():
            return
        a.state = WAITING
        self.tell(f'Finish signing in to {NAMES[name]} on your computer.' if name == 'claude' else 'Asking Codex for a code...')
        threading.Thread(target=self._login, args=(a,), daemon=True).start()

    def _login(self, a):
        """Each program does its own sign-in. Nothing the person types there passes through here."""
        x = a.exe()
        try:
            if a.name == 'claude':
                k = dict(creationflags=0x10) if WIN else dict(stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                a.proc = subprocess.Popen([x, 'auth', 'login'], env=a.env(), **k)
                a.proc.wait(900)
            else:
                a.proc = subprocess.Popen([x, 'login', '--device-auth'], env=a.env(), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                          stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace', **quiet())
                timer = threading.Timer(900, a.proc.kill)
                timer.daemon = True
                timer.start()
                said = ''
                for line in a.proc.stdout:
                    said += re.sub(r'\x1b\[[0-9;]*m', '', line)
                    link, code = re.search(r'https://auth\.openai\.com/\S+', said), re.search(r'^\s*([A-Z0-9]{4}-[A-Z0-9]{4,5})\s*$', said, re.M)
                    if link and code and not self.qr:
                        self.show('Sign in to Codex', 'Scan this with your phone, sign in, then type:', code[1], link[0])
                        self.tell('Waiting for you to sign in to Codex.')
                a.proc.wait(10)
                timer.cancel()
        except (OSError, subprocess.TimeoutExpired):
            if a.proc and a.proc.poll() is None:
                a.proc.kill()
        a.proc = None
        a.look()
        if a.name == 'codex':
            self.hide()
        if a.state == IN:
            self.box['tool'] = a.name
        self.tell('' if a.state == IN else f'Signing in to {NAMES[a.name]} didn\'t finish.')

    def show(self, title, one, two, data):
        m = qr.make(data)
        with self.lock:
            self.qr = f'QR\t{len(m)}\t{title}\t{one}\t{two}\t' + ''.join(str(x) for r in m for x in r)
            self.changed(self.qr)

    def hide(self):
        with self.lock:
            self.qr = None
            self.changed('QR\t0')

    def watch(self):
        """Keeps the sign-in states right when something changes outside of this window."""
        while True:
            for a in self.who.values():
                if a.state != WAITING:
                    was = a.state
                    a.look()
                    if was != a.state:
                        self.tell()
            time.sleep(60)

    def fresh(self):
        with self.lock:
            if self.job == WORKING:
                return
            self.box['talk'] = {}
            self.msgs = []
            self.changed('CLEAR')
            self.tell('It\'s built. Choose Install to put it on this Wii.' if self.ready else '')


WORK = threading.Lock()                            # one change to the sources at a time


def asleep(allowed):
    if WIN:
        import ctypes
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 if allowed else 0x80000001)


# ---- the Wii --------------------------------------------------------------------------------------------------------
class WiiLink(socketserver.BaseRequestHandler):
    core = None

    def setup(self):
        self.out, self.buf, self.sent, self.got = queue.Queue(), b'', 0, 0
        self.request.settimeout(20)
        self.request.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)

    def line(self, most=2000):
        while b'\n' not in self.buf:
            d = self.request.recv(4096)
            if not d or len(self.buf) > most:
                raise ConnectionError
            self.buf += d
        l, self.buf = self.buf.split(b'\n', 1)
        return l.decode('ascii', 'replace')

    def raw(self, s):
        self.request.sendall(s.encode('ascii', 'replace') + b'\n')

    def mark(self, way, n, text):
        return hmac.new(self.key, f'{way}{n} {text}'.encode('ascii', 'replace'), 'sha256').hexdigest()[:32]

    def tell(self, text):
        self.sent += 1
        self.raw(self.mark('P', self.sent, text) + ' ' + text)

    def handle(self):
        try:
            l = self.line().split(' ')
            if l[0] == 'NEW' and len(l) == 2:
                self.new(l[1])
            elif l[0] == 'HI' and len(l) == 3:
                self.hi(int(l[1]), bytes.fromhex(l[2]))
        except (OSError, ValueError, ConnectionError):
            pass

    def new(self, promise):
        mine = secrets.token_bytes(32)
        pub = x25519(mine) + secrets.token_bytes(32)
        self.raw('KEY ' + pub.hex())
        l = self.line()
        theirs = bytes.fromhex(l[4:])
        if len(theirs) != 64 or not hmac.compare_digest(digest(theirs), promise):
            return
        both = x25519(mine, theirs[:32]) + theirs + pub
        key = hashlib.sha256(b'K' + both).digest()
        code = f'{int.from_bytes(hashlib.sha256(b"C" + both).digest()[:4], "big") % 1000000:06d}'
        req = dict(code=code, answer=None, id=secrets.token_hex(8), where=self.client_address[0])
        c = self.core
        with c.lock:
            c.asking = [r for r in c.asking if r['where'] != req['where']][-3:] + [req]
            c.changed()
        try:
            self.request.settimeout(0.5)
            end = time.time() + 600
            while req['answer'] is None and time.time() < end:
                try:
                    if not self.request.recv(1):
                        return
                except TimeoutError:
                    pass
            if req['answer']:
                n = str(secrets.randbelow(2 ** 31 - 2) + 1)
                c.box['wiis'] = dict(c.box['wiis'], **{n: key.hex()})
                self.request.settimeout(10)
                self.raw('WELCOME ' + n)
        finally:
            with c.lock:
                c.asking = [r for r in c.asking if r is not req]
                c.changed()

    def hi(self, n, nonce):
        c = self.core
        key = c.box['wiis'].get(str(n))
        if not key or len(nonce) != 32:
            return self.raw('WHO')
        key, mine = bytes.fromhex(key), secrets.token_bytes(32)
        self.raw(f'ME {mine.hex()} {hmac.new(key, b"P" + nonce + mine, "sha256").hexdigest()}')
        self.me = str(n)
        self.key = hmac.new(key, b'S' + nonce + mine, 'sha256').digest()
        first = self.hear()
        if first != 'READY 1':
            return
        with c.lock:
            for x in c.all_lines():
                self.out.put(x)
            c.links.append(self)
            c.changed()
        try:
            threading.Thread(target=self.sender, daemon=True).start()
            self.request.settimeout(None)
            while True:
                self.obey(self.hear())
        finally:
            with c.lock:
                c.links.remove(self)
                c.changed()
            self.out.put(None)

    def hear(self):
        l = self.line()
        self.got += 1
        if len(l) < 33 or not hmac.compare_digest(l[:32], self.mark('W', self.got, l[33:])):
            raise ConnectionError
        return l[33:]

    def sender(self):
        try:
            while True:
                try:
                    x = self.out.get(timeout=5)
                except queue.Empty:
                    x = 'PING'
                if x is None:
                    return
                self.tell(x)
        except OSError:
            try:
                self.request.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    def obey(self, text):
        c = self.core
        w = text.split('\t')
        if w[0] == 'ASK':
            c.ask('\t'.join(w[1:]))
        elif w[0] == 'STOP':
            c.stop_work()
        elif w[0] == 'USE':
            c.choose(w[1])
        elif w[0] == 'LOGIN':
            c.login(w[1])
        elif w[0] == 'FRESH':
            c.fresh()
        elif w[0] == 'CLOSE':
            c.hide()
        elif w[0] == 'ON':
            c.on_card(int(w[1]))
        elif w[0] == 'PHONE':
            here = self.request.getsockname()[0]
            c.show('Write from your phone', 'Scan this. Your phone has to be on the same Wi-Fi.', f'http://{here}:{WEB}', f'http://{here}:{WEB}/#{c.box["phone_key"]}')
        elif w[0] == 'GET':
            n, at, r = int(w[1]), int(w[2]), c.ready
            if r and r['id'] > 0 and 0 <= n < len(r['files']) and at >= 0:
                self.out.put(f'DATA\t{n}\t{at}\t' + base64.b64encode(r['files'][n]['data'][at:at + 24576]).decode())
        elif w[0] == 'BYE':
            c.box['wiis'] = {k: v for k, v in c.box['wiis'].items() if k != self.me}
            raise ConnectionError


class Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = not WIN
    daemon_threads = True


def answer_calls(port):
    """The Wii calls out on the network; this answers with where to connect."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.bind(('', FIND))
    name = plain(socket.gethostname(), 32) or 'computer'
    while True:
        try:
            d, a = s.recvfrom(64)
            if d == b'AFTERGLOW?':
                s.sendto(f'AFTERGLOW! {port} {name}'.encode(), a)
        except OSError:
            time.sleep(0.2)


# ---- the page on the computer and the phone ---------------------------------------------------------------------------
class Web(http.server.BaseHTTPRequestHandler):
    core = None
    protocol_version = 'HTTP/1.1'

    def log_message(self, *a):
        pass

    def send(self, code, body, kind='application/json'):
        body = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        for k, v in {'Content-Type': kind + '; charset=utf-8', 'Content-Length': str(len(body)), 'Cache-Control': 'no-store', 'X-Frame-Options': 'DENY',
                     'X-Content-Type-Options': 'nosniff', 'Referrer-Policy': 'no-referrer',
                     'Content-Security-Policy': "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'"}.items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def role(self):
        host = (self.headers.get('Host') or '').rsplit(':', 1)[0]
        try:
            ipaddress.ip_address(host)             # a name here could be a web page pretending to be this one
        except ValueError:
            return None
        k = self.headers.get('X-Key') or ''
        if hmac.compare_digest(k.encode(), self.core.box['pc_key'].encode()) and self.client_address[0] == '127.0.0.1':
            return 'pc'
        return 'phone' if hmac.compare_digest(k.encode(), self.core.box['phone_key'].encode()) else None

    def do_GET(self):
        if self.path == '/':
            return self.send(200, (HERE / 'page.html').read_bytes(), 'text/html')
        role = self.role()
        if not self.path.startswith('/state/') or not role:
            return self.send(403, {})
        c = self.core
        try:
            seen = int(self.path[7:])
        except ValueError:
            seen = -1
        with c.lock:
            if c.version == seen:
                c.news.wait(20)
            d = dict(version=c.version, role=role, job=c.job, note=c.note, tool=c.box['tool'], msgs=c.msgs, wii=len(c.links), setup=c.setup_done,
                     have={k: a.state for k, a in c.who.items()}, names=NAMES,
                     ready=c.ready and dict(title=c.ready['title'], files=[f['name'] for f in c.ready['files'] if f['name']]),
                     asking=[dict(id=r['id'], code=r['code']) for r in c.asking] if role == 'pc' else [])
        self.send(200, d)

    def do_POST(self):
        role = self.role()
        n = int(self.headers.get('Content-Length') or 0)
        if not role or n > 20000:
            self.close_connection = True
            return self.send(403, {})
        try:
            d = json.loads(self.rfile.read(n))
            do, x = d['do'], d.get('x', '')
        except (ValueError, KeyError, TypeError):
            return self.send(400, {})
        c = self.core
        if do == 'ask':
            c.ask(str(x))
        elif do == 'stop':
            c.stop_work()
        elif do == 'discard':
            c.discard()
        elif do == 'fresh':
            c.fresh()
        elif do == 'use':
            c.choose(x)
        elif role == 'pc' and do == 'login':
            c.login(x)
        elif role == 'pc' and do == 'answer':
            for r in c.asking:
                if r['id'] == x.get('id'):
                    r['answer'] = bool(x.get('yes'))
        elif role == 'pc' and do == 'forget':
            c.box['wiis'] = {}
            c.box['phone_key'] = secrets.token_hex(16)
            for l in list(c.links):
                l.request.close()
        self.send(200, {})


class WebServer(http.server.ThreadingHTTPServer):
    allow_reuse_address = not WIN
    daemon_threads = True


def main():
    core = Core()
    WiiLink.core = Web.core = core
    try:
        web = WebServer(('', WEB), Web)
    except OSError:
        print('Afterglow AI is already running on this computer. Close the other window first.')
        return 1
    wii = Server(('', 0 if os.environ.get('AFTERGLOW_ANYPORT') else FIND + 1), WiiLink)
    for t, a in ((web.serve_forever, ()), (wii.serve_forever, ()), (answer_calls, (wii.server_address[1],)), (core.watch, ())):
        threading.Thread(target=t, args=a, daemon=True).start()
    page = f'http://127.0.0.1:{WEB}/#{core.box["pc_key"]}'
    print('Afterglow AI is running. Keep this window open while you use it on the Wii.\nThe page for this computer: ' + page)
    if not os.environ.get('AFTERGLOW_NOPAGE'):
        webbrowser.open(page)
    core.tell('Getting ready. The first time takes a few minutes.')
    core.setup()
    print('Ready.' if core.setup_done else 'Not ready.')
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        core.stop_work()
    return 0


if __name__ == '__main__':
    sys.exit(main())
