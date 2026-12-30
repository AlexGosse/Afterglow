"""Run synthetic differential tests for the Wii PPC migration."""
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
zig = os.getenv("ZIG", "zig")
if not __debug__:
    raise SystemExit("Python assertions must be enabled")
subprocess.run([zig, "version"], check=True)
subprocess.run([sys.executable, ROOT / "tools/assembly/core_objects.py"], cwd=ROOT, check=True)
for script in ("ppc/check", "ppc/audio", "ppc/menu", "ppc/games", "fade/check",
               *(f"cores/{p.stem}" for p in sorted((ROOT / "tests/cores").glob("*.py"))
                 if not p.name.startswith("_"))):
    print(f"Testing {script}", flush=True)
    args = ["--zig", zig] if script == "fade/check" else []
    subprocess.run([sys.executable, ROOT / "tests" / (script + ".py"), *args],
                   cwd=ROOT, check=True)
