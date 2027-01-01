"""Writes THIRD-PARTY.txt: the licenses of everything that is built into the Windows program. Run it after changing Cargo.toml."""
import json
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
TARGET = 'x86_64-pc-windows-msvc'
meta = json.loads(subprocess.check_output(['cargo', 'metadata', '--format-version=1', '--locked', '--filter-platform', TARGET], cwd=HERE))
packages = {p['id']: p for p in meta['packages']}
nodes = {n['id']: n for n in meta['resolve']['nodes']}
todo, used = [meta['resolve']['root']], set()
while todo:
    i = todo.pop()
    if i in used:
        continue
    used.add(i)
    todo += [d['pkg'] for d in nodes[i]['deps'] if any(k['kind'] is None for k in d['dep_kinds'])]
used.remove(meta['resolve']['root'])
texts, without = {}, []
for p in sorted((packages[i] for i in used), key=lambda p: p['name']):
    folder = Path(p['manifest_path']).parent
    found = [f for f in sorted(folder.iterdir()) if f.is_file() and f.name.upper().startswith(('LICEN', 'COPYING', 'NOTICE', 'COPYRIGHT', 'UNLICENSE'))]
    name = f"{p['name']} {p['version']} ({p['license']})"
    for f in found:
        text = '\n'.join(l.rstrip() for l in f.read_text('utf-8', 'replace').strip().splitlines())
        texts.setdefault(text, []).append(name)
    if not found:
        without.append(f"{name}, {', '.join(p['authors']) or 'its authors'}, {p['repository']}")
out = ['The Afterglow installer is free software under the GNU General Public License, version 3 or later.',
       'Its source: https://github.com/AlexGosse/Afterglow, folder installer.', '',
       'It contains these parts. Their letters are Outfit, under the SIL Open Font License 1.1.', '']
if without:
    out += ['These come without a license file. The license that they name is in brackets:', *['  ' + w for w in without], '']
for text, names in sorted(texts.items(), key=lambda t: t[1][0]):
    out += ['=' * 78, *names, '=' * 78, text, '']
(HERE / 'THIRD-PARTY.txt').write_text('\n'.join(out), 'utf-8', newline='\n')
print(len(used), 'parts,', len(texts), 'texts,', len(without), 'without a file')
