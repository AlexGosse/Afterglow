"""Melee's first character screen: the Gecko code g_first_press.bin (kernel/gecko/firstpress in start-menu.patch).
melee_first_press.py TREE: the Nintendont sources with nintendont/start-menu.patch applied. Runs the code alone; it does not
run Melee."""
from pathlib import Path
import struct
import sys

from unicorn import Uc, UC_ARCH_PPC, UC_MODE_BIG_ENDIAN, UC_MODE_PPC32
from unicorn import ppc_const as P

code = (Path(sys.argv[1]) / "kernel/gecko/g_first_press.bin").read_bytes()
head, lines = struct.unpack(">II", code[:8])
assert head == 0xC2261E5C and len(code) == 8 + lines * 8 and code[-4:] == bytes(4)
AT, HAND, STACK, ROUTING = 0x80002000, 0x80100000, 0x80200000, 0x80479D30
BOX, BACK = 0x80261F38, 0x80261E60
u = Uc(UC_ARCH_PPC, UC_MODE_PPC32 | UC_MODE_BIG_ENDIAN)
u.mem_map(0x80000000, 0x800000)
# What the codehandler does with the last word: a branch to the instruction after the hook.
u.mem_write(AT, code[8:-4] + struct.pack(">I", 0x48000000 | (BACK - (AT + len(code) - 12)) & 0x3FFFFFC))
u.reg_write(P.UC_PPC_REG_MSR, u.reg_read(P.UC_PPC_REG_MSR) | 0x2000)
keep = [getattr(P, f"UC_PPC_REG_{i}") for i in range(32) if i not in (3, 12)]


def run(x, y, mode=2, before=0x28, screen=0):
    for i, r in enumerate(keep):
        u.reg_write(r, 0x11110000 + i)
    u.reg_write(P.UC_PPC_REG_31, HAND)
    u.reg_write(P.UC_PPC_REG_1, STACK)
    u.reg_write(P.UC_PPC_REG_LR, 0x1234)
    old = [u.reg_read(r) for r in keep]
    u.mem_write(HAND + 0xC, struct.pack(">ff", x, y))
    u.mem_write(STACK + 0x88, struct.pack(">f", -30.5))
    u.mem_write(ROUTING, bytes([mode, mode, before, 0, screen, 0]))
    ends = []
    hook = u.hook_add(4, lambda uc, a, n, d: (ends.append(a), uc.emu_stop()) if a in (BOX, BACK) else None)
    u.emu_start(AT, 0, count=200)
    u.hook_del(hook)
    assert [u.reg_read(r) for r in keep] == old and u.reg_read(P.UC_PPC_REG_LR) == 0x1234
    if ends[0] == BACK:
        assert struct.unpack(">d", struct.pack(">Q", u.reg_read(P.UC_PPC_REG_FPR1)))[0] == -30.5
    return ends[0] == BOX


for port in range(4):
    x = 15.0 * port - 31.0
    assert run(x, -21.5)                                     # first visit, hand untouched: no list
    assert not run(x + .01, -21.5) and not run(x, -21.49)    # moved: as in the original
    assert not run(x, -2.5)                                  # Tournament and Friendlies: starts elsewhere
    for screen in (1, 2, 3, 4):
        assert not run(x, -21.5, screen=screen)              # back from the stages, a match or the results
    for before in (0, 1, 0x18, 0x2D):
        assert not run(x, -21.5, before=before)              # from the menus
print("Melee's first character screen: every case is right")
