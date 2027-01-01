/* Guest registers that live in registers of the Wii across functions, and
 * never go to memory while translated code runs. Only their lower halves
 * are there, so a register with a bit in ag_wide_regs is not one of them.
 * Register-Cache.c has the same list. C functions keep all of these, and the
 * dispatcher loads what it has in them again.
 *
 * C code that looks at the guest's registers finds them in memory:
 * guest_clock.S and the dispatcher store them first, and load them after. */
	.macro each_pin do
	\do 29,26			/* sp */
	\do 31,22			/* ra */
	\do 2,21			/* v0 */
	\do 4,20			/* a0 */
	\do 5,19			/* a1 */
	.endm
	.set PINS_HI,0xa000			/* their bits, like ag_wide_regs */
	.set PINS_LO,0x0034
	.set FIRST_PIN,16			/* no other guest register is here or above */
	.macro load_pin guest,host
	lwz \host,(8+4+8*\guest)(28)
	.endm
	.macro store_pin guest,host
	stw \host,(8+4+8*\guest)(28)
	.endm

	/* out becomes the Wii register of guest register reg, or 0, with cr0. */
	.macro pin reg,out,tmp
	lis \tmp,ag_pins@ha
	addi \tmp,\tmp,ag_pins@l
	lbzx \out,\tmp,\reg
	lis \tmp,ag_wide_regs@ha
	lwz \tmp,ag_wide_regs@l(\tmp)
	srw \tmp,\tmp,\reg			/* nothing is left for HI and LO */
	clrlwi \tmp,\tmp,31
	addi \tmp,\tmp,-1
	and. \out,\out,\tmp
	.endm
