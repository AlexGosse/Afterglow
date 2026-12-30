"""Estimate original source covered by new Broadway paths since Update 36."""
from collections import Counter, defaultdict
import io
import re
import subprocess
import tarfile
from pathlib import PurePosixPath
from inventory import ROOT, KINDS, source_group

BASE = "00a41c2"
GUARD = re.compile(rb"\b(AG_\w+|PPC_\w+|NES_PPC_\w+|NES_BROADWAY|SNES_COLOR_PPC|N64_NATIVE_IO|AFTERGLOW_PORTABLE)\b")


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def group(path):
    return source_group(path) if source_group(path).startswith("cores/") else "Other Wii code"


def source(lines, patch):
    keep = True
    for raw in lines:
        if patch:
            if raw.startswith(b"+++ b/"):
                keep = raw.rsplit(b".", 1)[-1].lower() in (b"c", b"cpp", b"cc", b"cxx", b"h", b"hpp", b"inc")
            if not keep or not raw.startswith(b"+") or raw.startswith(b"+++ "):
                yield b""
                continue
            raw = raw[1:]
        yield raw.strip()


def code(line):
    # Omit directives, simple comment lines, braces and numeric data tables.
    return bool(line and not line.startswith((b"#", b"//", b"/*", b"* ", b"*/"))
                and re.search(rb"[a-zA-Z_]", re.sub(rb"\b0[xX][0-9A-Fa-f]+[uUlL]*", b"", line)))


def report(rev, rows):
    counts = defaultdict(Counter)
    files = {}
    with tarfile.open(fileobj=io.BytesIO(git("archive", BASE))) as archive:
        for entry in archive:
            path = PurePosixPath(entry.name)
            if not entry.isfile() or path.parts[0] in ("tools", "tests", "ai-helper"):
                continue
            patch = path.suffix == ".patch"
            if not patch and KINDS.get(path.suffix.lower()) not in ("C", "C++", "include"):
                continue
            lines = archive.extractfile(entry).read().split(b"\n")
            files[entry.name] = (group(path), patch)
            counts[group(path)]["base"] += sum(map(code, source(lines, patch)))

    diff = git("diff", "--no-renames", "--no-color", "-U1000000", BASE, rev, "--",
               "*.c", "*.cpp", "*.h", "*.hpp", "*.cc", "*.inc", "*.patch")
    for section in re.split(rb"(?m)^diff --git a/", diff)[1:]:
        name = section.split(b" b/", 1)[0].decode()
        if name not in files or b"\n@@ " not in section:
            continue
        key, patch = files[name]
        stack = []
        lines = section.split(b"\n@@ ", 1)[1].split(b"\n")[1:]
        for raw, line in zip(lines, source((s[1:] for s in lines), patch)):
            if raw.startswith(b"-"):
                counts[key]["edited"] += int(code(line))
                continue
            if line.startswith(b"#"):
                line = b"#" + line[1:].lstrip()
            added = raw.startswith(b"+")
            if line.startswith(b"#if"):
                guard = GUARD.search(line) if added else None
                portable = line.startswith((b"#ifndef", b"#if !")) or b"|| defined(AFTERGLOW_PORTABLE)" in line
                stack.append(portable if guard else None)
            elif line.startswith(b"#else") and stack and stack[-1] is not None:
                stack[-1] = not stack[-1]
            elif line.startswith(b"#endif") and stack:
                stack.pop()
            elif not added and any(stack) and code(line):
                counts[key]["fallback"] += 1
    print("Update 36 source lines behind new PPC switches. Edited lines tracked separately.")
    for key, c in [*sorted(counts.items()), ("Combined", sum(counts.values(), Counter()))]:
        if c["base"]:
            print(f"{key:18} {c['fallback']:6}/{c['base']:6} ({c['fallback']/c['base']:.2%})  edited {c['edited']}")
    for label, prefix in (("Combined", ""), ("Emulators", "cores/"), ("Launcher", ("menu/", "nintendont"))):
        c = sum((v for k, v in rows.items() if k.startswith(prefix)), Counter())
        total = c["asm"] + c["C"] + c["C++"]
        if total:
            print(f"{label} standalone assembly share {c['asm']}/{total} ({c['asm']/total:.2%})")
