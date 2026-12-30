"""Count the source carried in a Git revision. No downloads or build tree needed."""
import argparse
from collections import Counter, defaultdict
import io
from pathlib import Path, PurePosixPath
import subprocess
import tarfile


ROOT = Path(__file__).resolve().parents[2]
KINDS = {".c": "C", ".cpp": "C++", ".cc": "C++", ".cxx": "C++",
         ".h": "include", ".hpp": "include", ".inc": "include",
         ".s": "asm", ".asm": "asm"}


def source_group(path):
    if path.parts[:2] == ("nintendont", "cores"):
        return "cores/" + path.parts[2]
    return path.parts[0]


def inventory(revision):
    def git(*args, data=None):
        return subprocess.check_output(["git", *args], cwd=ROOT, input=data)

    commit = git("rev-parse", "--verify", "--end-of-options", revision + "^{commit}").decode().strip()
    rows = defaultdict(Counter)
    assembly = set()

    def count(group, path, n):
        kind = KINDS.get(path.suffix.lower())
        if kind and n:
            rows[group][kind] += n
            if kind == "asm":
                assembly.add((group, str(path)))

    archive = git("archive", "--format=tar", commit)
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:") as tree:
        for entry in tree:
            path = PurePosixPath(entry.name)
            if not entry.isfile() or path.suffix.lower() not in (*KINDS, ".patch"):
                continue
            content = tree.extractfile(entry).read()
            if path.suffix.lower() == ".patch":
                # --numstat only reports counts. It never applies the patch.
                stats = git("apply", "--numstat", "-z", data=content)
                for record in stats.split(b"\0"):
                    if record:
                        added, _, target = record.split(b"\t", 2)
                        if added.isdigit():
                            count(str(path), PurePosixPath(target.decode()), int(added))
            else:
                count(source_group(path), path, len(content.splitlines()))
    return commit, rows, sorted(assembly)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("revision", nargs="?", default="HEAD")
    parser.add_argument("--list-asm", action="store_true", help="list standalone assembly paths")
    parser.add_argument("--progress", action="store_true", help="estimate coverage since Update 36")
    args = parser.parse_args()
    commit, rows, assembly = inventory(args.revision)
    print(commit)
    if args.progress:
        from progress import report
        return report(commit, rows)
    print("Physical lines including comments and blanks. Patch rows count additions only.")
    print(f"{'Group':40} {'C':>9} {'C++':>9} {'include':>9} {'asm':>9} {'total':>9}")
    for group, row in sorted(rows.items()):
        print(f"{group:40} {row['C']:9} {row['C++']:9} {row['include']:9} {row['asm']:9} {sum(row.values()):9}")
    if args.list_asm:
        for group, name in assembly:
            print(group, name)


if __name__ == "__main__":
    main()
