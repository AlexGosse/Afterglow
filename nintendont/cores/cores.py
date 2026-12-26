#!/usr/bin/env python3
"""Makes the linker script of the menu and its engines from the toolchain's own rvl.ld.
Usage: cores.py rvl.ld out.ld name...

Each engine gets the same addresses, from ROOM to the end of main memory, and becomes a section of its own; the menu ends
below that. The N64's starts lower: the menu keeps its own memory small while that one is there (engine.c). Small data stays with the menu's, because r13 points there whatever runs."""
import sys
ROOM, END = 0x81280000, 0x817F0000
OWN = {'n64': 0x80900000}
src, out, names = open(sys.argv[1]).read(), sys.argv[2], sys.argv[3:]
def once(a, b):
    global src
    assert src.count(a) == 1, a
    src = src.replace(a, b)
parts = ''
for n in names:
    f = f'*/{n}.o'	# with the /, or nes.o would be snes.o too
    parts += f'''
	. = {OWN.get(n, ROOM):#x};
	.core.{n} : {{
		*(.core.head.{n})
		{f}(.text .text.* .gnu.linkonce.t.*)
		{f}(.rodata .rodata.* .gnu.linkonce.r.*)
		{f}(.data .data.* .gnu.linkonce.d.*)
		. = ALIGN(4);
		__core_{n}_ctors = .;
		KEEP({f}(SORT(.init_array.*)))
		KEEP({f}(.init_array))
		__core_{n}_ctors_end = .;
		KEEP({f}(SORT(.ctors.*)))
		KEEP({f}(.ctors))
		__core_{n}_old_ctors_end = .;
		. = ALIGN(32);
		__core_{n}_file_end = .;
	}} :{n}
	.corebss.{n} (NOLOAD) : {{
		{f}(.bss .bss.* .gnu.linkonce.b.* COMMON)
		. = ALIGN(32);
		__core_{n}_end = .;
	}} :{n}
	ASSERT(. <= {END:#x}, "the {n} engine is too big")
'''
def small(kind):
    # what the C++ library has there is put back to how it was before each load (engine.c)
    return ''.join(f'''
		. = ALIGN(8);
		__core_{n}_{kind} = .;
		*/{n}.o(.{kind} .{kind}.*)
		. = ALIGN(8);
		__core_{n}_{kind}_end = .;''' for n in names) + '\n'
once('		*(.sdata)\n', small('sdata') + '		*(.sdata)\n')
once('		*(.dynsbss)\n', small('sbss') + '		*(.dynsbss)\n')
once('  bss2 PT_LOAD;\n', '  bss2 PT_LOAD;\n' + ''.join(f'  {n} PT_LOAD;\n' for n in names))
once('	. = 0x00003400;\n', parts + '\n	. = 0x00003400;\n')
once('__Arena1Hi = (0x817FEFF0);', f'__Arena1Hi = ({ROOM - 0x1010:#x});')
once('__stack = (0x817FEFF0)', f'__stack = ({ROOM - 0x1010:#x})')
# what libogc remembers about the graphics chip is behind the menu's memory, which would be in the N64's place: now before it
once('__Arena1Lo = (__intrstack_addr + 31) & (-32);', '__Arena1Lo = ((__intrstack_addr + 31) & (-32)) + 0x1000;')
once('__gxregs = (__Arena1Hi + 31) & (-32);', '__gxregs = (__intrstack_addr + 31) & (-32);')
open(out, 'w').write(src)
