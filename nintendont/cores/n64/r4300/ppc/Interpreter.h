/**
 * Wii64 - Interpreter.h
 * Copyright (C) 2007, 2008, 2009, 2010 Mike Slegeir
 * 
 * Defines and functions for calling the interpreter
 *
 * Wii64 homepage: http://www.emulatemii.com
 * email address: tehpola@gmail.com
 *
 *
 * This program is free software; you can redistribute it and/
 * or modify it under the terms of the GNU General Public Li-
 * cence as published by the Free Software Foundation; either
 * version 2 of the Licence, or any later version.
 *
 * This program is distributed in the hope that it will be use-
 * ful, but WITHOUT ANY WARRANTY; without even the implied war-
 * ranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.
 * See the GNU General Public Licence for more details.
 *
**/

#ifndef INTERPRETER_H
#define INTERPRETER_H

/* decodeNInterpret(MIPS_instr, unsigned int PC):
	1) Saves state
	2) Calls prefetch_opcode(instr)               (Decodes)
	3) Calls interp_ops[MIPS_GET_OPCODE(instr)]() (Interprets)
	4) Restores state
 */
unsigned int decodeNInterpret(MIPS_instr, unsigned int, int);

// These defines tell the recompiler to interpret
//  rather than recompile the instruction

//#define INTERPRET_DW

#define INTERPRET_DMULT
#define INTERPRET_DMULTU

//#define INTERPRET_HILO

//#define INTERPRET_J
//#define INTERPRET_JAL
#define INTERPRET_JR
#define INTERPRET_JALR
//#define INTERPRET_BC
//#define INTERPRET_BRANCH

#define INTERPRET_SYSCALL
#define INTERPRET_BREAK
#define INTERPRET_TRAPS

//#define INTERPRET_LL
//#define INTERPRET_SC

//#define INTERPRET_COP0
//#define INTERPRET_MFC0
//#define INTERPRET_MTC0
//#define INTERPRET_TLB
//#define INTERPRET_ERET
#define INTERPRET_TLBR
#define INTERPRET_TLBWI
#define INTERPRET_TLBWR
#define INTERPRET_TLBP

//#define INTERPRET_FP

//#define INTERPRET_FP_SQRT

#endif

