"""Preflight and optionally launch a fresh Afterglow Dolphin test profile."""
import argparse
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
PATCH = HERE.parent / "nintendont" / "start-menu.patch"
CORES = ("nes", "snes", "gba", "n64")


def validate(loader, version):
    menu = (loader / "loader.dol").read_bytes()
    if f"AFTERGLOW_UPDATE={version};".encode() not in menu:
        raise ValueError(f"Expected Afterglow update {version}")
    if b"sd:/wiiflow/trace.txt" not in menu:
        raise ValueError("Missing Dolphin trace marker. Rebuild cleanly with EXTRA=-DDOLPHIN_TEST")
    for name in CORES:
        path = loader / "cores-out" / (name + ".core")
        with path.open("rb") as stream:
            tag = stream.read(32)
            if len(tag) != 32 or not tag.rstrip(b"\0") or tag not in menu or not stream.read(1):
                raise ValueError(f"Invalid or mismatched engine {path}")


def launch(dolphin, loader, fixture):
    runs = HERE / "runs"
    runs.mkdir(exist_ok=True)
    if runs.resolve() != runs or (fixture and runs.is_relative_to(fixture)):
        raise ValueError("Use a local runs directory outside the fixture")
    root = Path(tempfile.mkdtemp(prefix="test-", dir=runs))
    sd = root / "sd"
    if fixture:
        for entry in fixture.rglob("*"):
            if entry.is_symlink() or entry.resolve() != entry:
                raise ValueError(f"Fixture must contain ordinary files and directories only: {entry}")
        shutil.copytree(fixture, sd)
    app = sd / "apps" / "wiiflow"
    (app / "cores").mkdir(parents=True, exist_ok=True)
    shutil.copyfile(loader / "loader.dol", app / "boot.dol")
    for name in CORES:
        core = name + ".core"
        shutil.copyfile(loader / "cores-out" / core, app / "cores" / core)
    print(f"Disposable run folder: {root}", flush=True)
    return subprocess.call([dolphin, "--user", root / "profile",
                            "--config", "Dolphin.Core.WiiSDCard=True",
                            "--config", "Dolphin.Core.WiiSDCardEnableFolderSync=True",
                            "--config", f"Dolphin.General.WiiSDCardSyncFolder={sd}",
                            "--exec", loader / "loader.dol"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dolphin", help="Path to Dolphin executable, or set DOLPHIN_EXE")
    parser.add_argument("--loader", type=Path, help="Patched Nintendont loader directory")
    parser.add_argument("--fixture", type=Path, help="Optional local copy of test SD contents")
    parser.add_argument("--launch", action="store_true", help="Start Dolphin after all checks pass")
    args = parser.parse_args()
    version = re.search(rb'\+#define UPDATE_NUMBER\s+"([0-9.]+)"', PATCH.read_bytes())[1].decode()
    print(f"Afterglow update {version}")
    dolphin = shutil.which(args.dolphin or os.getenv("DOLPHIN_EXE") or "Dolphin")
    print("Dolphin:", dolphin or "missing, specify --dolphin")
    for cmd in ("make", "powerpc-eabi-gcc", "arm-none-eabi-gcc"):
        print(f"Build dependency {cmd}:", shutil.which(cmd) or "not on PATH")
    if args.loader is None:
        print("Supply --loader to check the menu and four matching cores.")
        return 1
    loader = args.loader.resolve()
    validate(loader, version)
    print("Menu version, test marker and engine tags match.")
    fixture = args.fixture.resolve() if args.fixture else None
    if fixture and not fixture.is_dir():
        raise ValueError("Missing fixture directory")
    if not dolphin:
        return 1
    return launch(dolphin, loader, fixture) if args.launch else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError) as error:
        sys.exit(str(error))
