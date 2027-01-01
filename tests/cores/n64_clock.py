"""The shortcuts of guest_clock.S for Status and for device registers.

ag_clock_status and ag_clock_mem leave out the C functions where nothing can
come of them. Each random state runs through the shortcut and through the real
C functions. Both have to leave the same guest registers, Status, Cause, clock
and floating-point switch, and ask for an interrupt in the same cases. A loop
that waits for PI or SI may only move the clock up to the next interrupt.
"""
from pathlib import Path
import random
import re
import struct
import tempfile

from n64_dynacache import CORE, CPU, build
from n64_dynawrap import sources
from nes_engine import SRC, DST, invoke


def harness(tmp):
    sources(tmp)
    memory = (CORE/"gc_memory/memory.h").read_text()
    regs = (CORE/"gc_memory/memory.c").read_text()
    table = regs[regs.index("#define AG_PLAIN"):regs.index("_Static_assert(__builtin_offsetof(mips_register")]
    interrupts = (CPU/"interupt.c").read_text()
    check = re.search(r"void check_interupt\(\)\n\{.*?\n\}\n", interrupts, re.S)[0]
    wrappers = (CORE/"r4300/ppc/Wrappers.c").read_text()
    status = re.search(r"unsigned int dyna_cop0_status\(.*?\n\}\n", wrappers, re.S)[0]
    (tmp/"routines.c").write_text("")
    (tmp/"replay.c").write_text('#include "types.h"\n' + """
""" + "".join(re.search(r"typedef struct _%s\n\{.*?\n\} \w+;\n" % n, memory, re.S)[0]
              for n in ("SP_register", "DPC_register", "mips_register", "PI_register", "SI_register")) + """
SP_register sp_register; DPC_register dpc_register; mips_register MI_register; PI_register pi_register; SI_register si_register;
""" + table.replace("ag_plain_registers", "plain") + """
struct { unsigned long address, *from; } ag_plain_registers[32];
R4300 r4300; unsigned long count_per_op; unsigned interrupt_unsafe_state, ag_wide_regs;
static interupt_queue *q, queued; static unsigned irqs, calls, fpr;
#define queue_malloc(n) (&queued)
#define cp0_cycle_count ((long)(Count-r4300.next_interrupt))
#define INTR_UNSAFE_R4300 1
void set_fpr_pointers(int v) { fpr=v; }
void update_count(void) { Count+=((r4300.pc-r4300.last_pc)>>2)*count_per_op; r4300.last_pc=r4300.pc; }
void gen_interupt(void) { irqs++; if((Status&7)==1 && Status&Cause&0xff00) r4300.pc=0x80000180; }
""" + check + status.replace("{", "{ calls++;", 1) + """
unsigned dyna_mem(unsigned a, unsigned rt, int n, unsigned type, unsigned pc, int slot, int reverse) {
    calls++;
    for(int i=0;i<n;i++,rt++,a+=4) {
        long v=0;
        for(int j=0;j<32;j++) if(a && plain[j].address==a) v=*plain[j].from;
        r4300.gpr[rt]=type ? (unsigned long)v : (long long)v;
    }
    return 0;
}
unsigned decodeNInterpret(unsigned a,unsigned b,int c) { __builtin_trap(); }
unsigned dyna_check_cop1_unusable(unsigned a,int b) { __builtin_trap(); }
void ag_widen_regs(unsigned a) { __builtin_trap(); }
void call(const unsigned *args, unsigned *left, void *function, unsigned before);
void ag_clock_status(void); void ag_status_in_c(void); void ag_clock_mem(void);
typedef struct { unsigned args[7], clock, kind, per_op, next, status, cause, intr, mask, wide, device, fast; } Case;
_Static_assert(__builtin_offsetof(R4300,reg_cop0[13])==348,"Cause");
void replay(const Case *c, unsigned n, unsigned *out) {
    for(int j=0;j<32;j++) { ag_plain_registers[j].address=c->fast ? plain[j].address : 0; ag_plain_registers[j].from=plain[j].from; }
    for(;n--;c++) {
        for(int i=0;i<34;i++) r4300.gpr[i]=i ? (long long)(long)(i*0x91234567+c->clock) : 0;
        q=0; irqs=calls=fpr=0; count_per_op=c->per_op; r4300.next_interrupt=c->next;
        r4300.pc=r4300.delay_slot=r4300.noCheckInterrupt=0;
        Status=c->status; Cause=c->cause; ag_wide_regs=c->wide;
        sp_register.sp_status_reg=c->device; dpc_register.dpc_status=~c->device; pi_register.read_pi_status_reg=c->device>>2; si_register.si_status=c->device>>4;
        MI_register.mi_intr_reg=c->intr; MI_register.mi_intr_mask_reg=c->mask;
        extern unsigned ag_unpinned; ag_unpinned=c->wide;
        call(c->args,out,c->kind ? ag_clock_mem : c->fast ? ag_clock_status : ag_status_in_c, c->kind ? c->status : c->args[1]);
        unsigned now[]={r4300.next_interrupt,Status,Cause,fpr,irqs,calls,irqs ? r4300.pc : 0,r4300.delay_slot,r4300.noCheckInterrupt};
        for(int i=0;i<9;i++) out[3+i]=now[i];
        for(int i=0;i<34;i++) { out[12+2*i]=r4300.gpr[i]>>32; out[13+2*i]=r4300.gpr[i]; }
        out+=80;
    }
}
""")
    (tmp/"call.S").write_text("""
#include "pins.inc"
    .globl call
call:
    stwu 1,-128(1)
    mflr 0
    stw 0,132(1)
    stmw 14,16(1)
    mr 30,4
    mtctr 5
    rlwinm 0,6,0,2,2                /* the switch as translated code has it */
    cmpwi 7,0,0
    lis 28,r4300@ha
    addi 28,28,r4300@l
    each_pin load_pin
    lwz 17,28(3)
    lwz 9,24(3)
    lwz 8,20(3)
    lwz 7,16(3)
    lwz 6,12(3)
    lwz 5,8(3)
    lwz 4,4(3)
    lwz 3,0(3)
    bctrl
    stw 3,0(30)
    stw 17,4(30)
    mfcr 0
    rlwinm 0,0,31,31,31
    stw 0,8(30)
    /* Only what is pinned has to be in its register. */
    bl ag_pins_out
    lmw 14,16(1)
    lwz 0,132(1)
    mtlr 0
    addi 1,1,128
    blr
""")
    return build(tmp, False, (tmp/"call.S",), assembly="guest_clock.S", flags=("-I", CORE, "-w"))


def main():
    rng = random.Random(12)
    with tempfile.TemporaryDirectory() as folder:
        tmp = Path(folder)
        machine = harness(tmp)
    plain = (0xa4040010, 0xa410000c, 0xa4300008, 0xa430000c, 0xa4600010, 0xa4800018)
    skipped = seen = 0
    saved = [0, 0]
    steps = [0, 0]
    for trial in range(300):
        cases = []
        while len(cases) < 40:
            kind, per_op, pc = rng.randrange(2), rng.choice([1, 2, 2, 3]), 0x80000000+4*rng.getrandbits(20)
            index = pc >> 2 & 1023
            far = rng.choice([rng.randrange(-3, 6)*per_op, 1, rng.randrange(1, 400), rng.getrandbits(28)])
            clock = -index*per_op-far
            old, new = (rng.getrandbits(32) & rng.choice([0xffffffff, 0x3400ff01]) for _ in range(2))
            if rng.random() < .8:
                new = old ^ rng.choice([1, 1, 0xff00, 0x20000000, 0x400])
            if rng.random() < .7:
                new = new & ~7 | 1
            args = [pc, old, new, rng.randrange(2), 0, 0, 0]
            if kind:
                args = [rng.choice([*plain, *plain, rng.choice(plain)+rng.choice([4, -4, 0x20000000, 1 << 16, 0x20]), 0xa4000000]),
                        rng.randrange(1, 32), 1 if rng.random() < .9 else 2, 0 if rng.random() < .9 else 4, pc, rng.randrange(2), 0]
                args[1] = min(args[1], 30)
            case = [*args, clock, kind, per_op, rng.getrandbits(32), old if kind else new, rng.getrandbits(32) & rng.choice([0xffffffff, 0x7c, 0x47c]),
                    rng.choice([0, rng.getrandbits(6)]), rng.getrandbits(6), rng.choice([0, 0, rng.getrandbits(32)]) & ~1,
                    rng.getrandbits(32) & rng.choice([0xffffffff, 0])]
            cases.append(case)
            if kind and rng.random() < .5:      # the same again, after one round of a loop
                again = list(case)
                again[7] += rng.choice([4, 9, 32, 33, 500, -50])*per_op
                cases.append(again)
        outs = []
        for fast in (0, 1):
            data = b"".join(struct.pack(">18I", *(v & 0xffffffff for v in (*c, fast))) for c in cases)
            out, n = invoke(machine, "replay", (SRC, len(cases), DST), {SRC: data, DST: bytes(320*len(cases))}, trial < 20)
            outs.append([struct.unpack_from(">80I", out[DST], 320*i) for i in range(len(cases))])
            steps[fast] += n
        for i, (c, a, b) in enumerate(zip(cases, *outs)):
            a, b = list(a), list(b)
            s32 = lambda x: (x & 0xffffffff ^ 1 << 31)-(1 << 31)
            assert b[1] == a[1] or c[8], (trial, i, [hex(v & 0xffffffff) for v in c], a[:12], b[:12])
            if b[1] != a[1]:            # a wait goes on at the next interrupt
                before = cases[i-1]
                busy = c[16] >> {0xa4600010: 2, 0xa4800018: 4}[c[0]] & 3
                assert c[8] and busy and before[:7] == c[:7] and 0 <= c[7]-before[7] <= 32*c[9], (trial, i, c, before, a[1], b[1])
                assert s32(a[1]) == c[7] < s32(b[1]) == -(c[4] >> 2 & 1023)*c[9], (trial, i, c)
                skipped += 1
                b[1] = a[1]
            calls = a.pop(8), b.pop(8)
            saved[c[8]] += calls[0]-calls[1]
            assert a == b, (trial, i, [hex(v & 0xffffffff) for v in c], [(j, hex(x), hex(y)) for j, (x, y) in enumerate(zip(a, b)) if x != y])
            seen += a[7] != 0
    assert skipped > 50 and seen > 50 and min(saved) > 1500, (skipped, seen, saved)
    print("PASS 12,000 calls,", saved[0], "changes of Status and", saved[1], "reads without C,", skipped, "waits cut short,", seen, "interrupts.",
          "Instructions with / without the shortcuts", steps[1], steps[0])


if __name__ == "__main__":
    main()
