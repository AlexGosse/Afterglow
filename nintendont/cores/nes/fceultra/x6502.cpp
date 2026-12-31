/* FCE Ultra - NES/Famicom Emulator
 *
 * Copyright notice for this file:
 *  Copyright (C) 2002 Xodnizel
 *
 * This program is free software; you can redistribute it and/or modify
 * it under the terms of the GNU General Public License as published by
 * the Free Software Foundation; either version 2 of the License, or
 * (at your option) any later version.
 *
 * This program is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
 * GNU General Public License for more details.
 *
 * You should have received a copy of the GNU General Public License
 * along with this program; if not, write to the Free Software
 * Foundation, Inc., 51 Franklin Street, Fifth Floor, Boston, MA  02110-1301  USA
 */

#include "types.h"
#include "x6502.h"
#include "fceu.h"
#include "debug.h"
#include "sound.h"
#ifdef _S9XLUA_H
#include "fceulua.h"
#endif

#include "../cpu.h"
#ifdef NES_PPC_ALU
#include "cart.h"
#endif
#include "x6502abbrev.h"

#include <cstring>
X6502 X;
uint32 timestamp;
uint32 soundtimestamp;
void (*MapIRQHook)(int a);

#define ADDCYC(x) \
{                 \
 int __x=x;       \
 _tcount+=__x;    \
 _count-=__x*48;  \
 timestamp+=__x;  \
 if(!overclocking) soundtimestamp+=__x; \
}

static X6502_MemHook* readMemHook = nullptr;
static X6502_MemHook* writeMemHook = nullptr;
static X6502_MemHook* execMemHook = nullptr;

void X6502_MemHook::Add(enum X6502_MemHook::Type type, void (*func)(unsigned int address, unsigned int value, void *userData), void *userData )
{
	X6502_MemHook** hookStart = nullptr;

	switch (type)
	{
		case Read:
			hookStart = &readMemHook;
		break;
		case Write:
			hookStart = &writeMemHook;
		break;
		case Exec:
			hookStart = &execMemHook;
		break;
	}
	if (hookStart == nullptr)
	{
		return;
	}

	if (*hookStart != nullptr)
	{
		X6502_MemHook* hook = *hookStart;

		while (hook->next != nullptr)
		{
			if ((hook->func == func) && (hook->userData == userData))
			{
				// Already registered
				//printf("LUA MemHook Already Registered\n");
				hook->refCount++;
				return;
			}
			hook = hook->next;
		}
		X6502_MemHook* newHook = new X6502_MemHook();
		newHook->type = type;
		newHook->func = func;
		newHook->userData = userData;
		newHook->refCount = 1;
		hook->next = newHook;
	}
	else
	{
		X6502_MemHook* newHook = new X6502_MemHook();
		newHook->type = type;
		newHook->func = func;
		newHook->userData = userData;
		newHook->refCount = 1;
		*hookStart = newHook;
	}
	//printf("LUA MemHook Added: %p\n", func);
}

void X6502_MemHook::Remove(enum X6502_MemHook::Type type, void (*func)(unsigned int address, unsigned int value, void *userData), void *userData )
{
	X6502_MemHook** hookStart = nullptr;

	switch (type)
	{
		case Read:
			hookStart = &readMemHook;
		break;
		case Write:
			hookStart = &writeMemHook;
		break;
		case Exec:
			hookStart = &execMemHook;
		break;
	}
	if (hookStart == nullptr)
	{
		return;
	}

	if (*hookStart != nullptr)
	{
		X6502_MemHook* hook = *hookStart;
		X6502_MemHook* prev =  nullptr;

		while (hook != nullptr)
		{
			if ((hook->func == func) && (hook->userData == userData))
			{
				hook->refCount--;
				
				if (hook->refCount <= 0)
				{
					if (prev != nullptr)
					{
						prev->next = hook->next;
					}
					else
					{
						*hookStart = hook->next;
					}
					delete hook;
					//printf("LUA MemHook Removed: %p\n", func);
				}
				return;
			}
			prev = hook;
			hook = hook->next;
		}
	}
}

//normal memory read
static INLINE uint8 RdMem(unsigned int A)
{
 _DB=ARead[A](A);
 if (readMemHook)
 {
	 readMemHook->call(A, _DB);
 }
 return(_DB);
}

#ifdef NES_PPC_ALU
/* Fetch only the code stream here. Mapper callbacks and hooks retain the
   original address, and a hook may change DB before the caller consumes it. */
static __attribute__((noinline)) uint8 nesReadCodeSlow(unsigned pc)
{
 return RdMem(pc);
}
static INLINE uint8 RdCode(unsigned pc)
{
 if (__builtin_expect(ARead[pc] == CartBR && !readMemHook, 1))
  return _DB = nesCodeByte(Page, pc);
 return nesReadCodeSlow(pc);
}
#else
#define RdCode RdMem
#endif

//normal memory write
static INLINE void WrMem(unsigned int A, uint8 V)
{
	BWrite[A](A,V);
 	if (writeMemHook)
 	{
 	        writeMemHook->call(A, V);
 	}
	_DB = V;
}

static INLINE uint8 RdRAM(unsigned int A)
{
#ifdef NES_PPC_ALU
  if (ARead[A] == nesReadLowRAM) _DB = RAM[A];
  else
#endif
  _DB=ARead[A](A);
  if (readMemHook)
  {
          readMemHook->call(A, _DB);
  }
  //bbit edited: this was changed so cheat substituion would work
  // return(_DB=RAM[A]);
  return(_DB);
}

static INLINE void WrRAM(unsigned int A, uint8 V)
{
	RAM[A]=V;
 	if (writeMemHook)
 	{
 	        writeMemHook->call(A, V);
 	}
	_DB = V;
}

uint8 X6502_DMR(uint32 A)
{
 ADDCYC(1);
 _DB=ARead[A](A);
  if (readMemHook)
  {
          readMemHook->call(A, _DB);
  }
 return(_DB);
}

void X6502_DMW(uint32 A, uint8 V)
{
 ADDCYC(1);
 BWrite[A](A,V);
 if (writeMemHook)
 {
         writeMemHook->call(A, V);
 }
 _DB = V;
}

#define PUSH(V) \
{       \
 uint8 VTMP=V;  \
 WrRAM(0x100+_S,VTMP);  \
 _S--;  \
}

#define POP() RdRAM(0x100+(++_S))

#ifdef NES_PPC_ALU
#define PUSH_PC() do { \
 if (!writeMemHook) nesPushPC(RAM, _S, _PC, _DB); \
 else { PUSH(_PC>>8); PUSH(_PC); } \
} while (0)
/* A read handler can redirect the next byte or inspect PC. Only combine
   the stack pair when both handlers are ordinary low RAM. */
static INLINE uint16 nesPopPC()
{
 const unsigned lo = 256 + (uint8)(_S + 1);
 const unsigned hi = 256 + (uint8)(_S + 2);
 if (!readMemHook && ARead[lo] == nesReadLowRAM && ARead[hi] == nesReadLowRAM) {
  _S += 2;
  return nesPointerWord(RAM, lo, hi, _DB);
 }
 _PC = POP();
 _PC |= POP()<<8;
 return _PC;
}
#else
#define PUSH_PC() do { PUSH(_PC>>8); PUSH(_PC); } while (0)
#endif

static uint8 ZNTable[256];
/* Some of these operations will only make sense if you know what the flag
   constants are. */

#ifdef NES_PPC_ALU
#define X_ZN(zort) _P=nesZN(_P, (zort))
#else
#define X_ZN(zort)      _P&=~(Z_FLAG|N_FLAG);_P|=ZNTable[zort]
#endif
#define X_ZNT(zort)  _P|=ZNTable[zort]

#ifdef NES_PPC_ALU
/* The operand read may itself change PC before the displacement is added. */
#define JR(cond) do { \
 if (cond) { \
  const uint8 disp = RdCode(_PC); \
  ADDCYC(nesRelative(_PC, disp)); \
 } else ++_PC; \
} while (0)
#else
#define JR(cond);  \
{    \
 if(cond)  \
 {  \
  uint32 tmp;  \
  int32 disp;  \
  disp=(int8)RdCode(_PC);  \
  _PC++;  \
  ADDCYC(1);  \
  tmp=_PC;  \
  _PC+=disp;  \
  if((tmp^_PC)&0x100)  \
  ADDCYC(1);  \
 }  \
 else _PC++;  \
}
#endif


#define LDA     _A=x;X_ZN(_A)
#define LDX     _X=x;X_ZN(_X)
#define LDY  _Y=x;X_ZN(_Y)

/*  All of the freaky arithmetic operations. */
#define AND  _A&=x;X_ZN(_A)
#define EOR  _A^=x;X_ZN(_A)
#define ORA  _A|=x;X_ZN(_A)

#ifdef NES_PPC_ALU
#define BIT _P=nesBit(_A, x, _P)
#define ADC nesAddCarry(_A, _P, x)
#define SBC nesSubCarry(_A, _P, x)
#define CMPL(a1,a2) nesCompare(a1, a2, _P)
#define AXS _X=nesCompare(_A & _X, x, _P)
#else
#define BIT  _P&=~(Z_FLAG|V_FLAG|N_FLAG);_P|=ZNTable[x&_A]&Z_FLAG;_P|=x&(V_FLAG|N_FLAG)
#define ADC  {  \
        uint32 l=_A+x+(_P&1);  \
        _P&=~(Z_FLAG|C_FLAG|N_FLAG|V_FLAG);  \
        _P|=((((_A^x)&0x80)^0x80) & ((_A^l)&0x80))>>1;  \
        _P|=(l>>8)&C_FLAG;  \
        _A=l;  \
        X_ZNT(_A);  \
       }

#define SBC  {  \
        uint32 l=_A-x-((_P&1)^1);  \
        _P&=~(Z_FLAG|C_FLAG|N_FLAG|V_FLAG);  \
        _P|=((_A^l)&(_A^x)&0x80)>>1;  \
        _P|=((l>>8)&C_FLAG)^C_FLAG;  \
        _A=l;  \
        X_ZNT(_A);  \
       }

#define CMPL(a1,a2) {  \
         uint32 t=a1-a2;  \
         X_ZN(t&0xFF);  \
         _P&=~C_FLAG;  \
         _P|=((t>>8)&C_FLAG)^C_FLAG;  \
		    }

/* Special undocumented operation.  Very similar to CMP. */
#define AXS      {  \
                     uint32 t=(_A&_X)-x;    \
                     X_ZN(t&0xFF);      \
                     _P&=~C_FLAG;       \
         _P|=((t>>8)&C_FLAG)^C_FLAG;  \
         _X=t;  \
        }

#endif

#define CMP    CMPL(_A,x)
#define CPX    CMPL(_X,x)
#define CPY          CMPL(_Y,x)

/* The following operations modify the byte being worked on. */
#define DEC         x--;X_ZN(x)
#define INC    x++;X_ZN(x)

#ifdef NES_PPC_ALU
#define ASL  nesShiftLeft<false>(x, _P)
#define ROL  nesShiftLeft<true>(x, _P)
#define LSR  nesShiftRight<false>(x, _P)
#define ROR  nesShiftRight<true>(x, _P)
#else
#define ASL  _P&=~C_FLAG;_P|=x>>7;x<<=1;X_ZN(x)
#define LSR  _P&=~(C_FLAG|N_FLAG|Z_FLAG);_P|=x&1;x>>=1;X_ZNT(x)

#define ROL  {  \
     uint8 l=x>>7;  \
     x<<=1;  \
     x|=_P&C_FLAG;  \
     _P&=~(Z_FLAG|N_FLAG|C_FLAG);  \
     _P|=l;  \
     X_ZNT(x);  \
    }
#define ROR  {  \
     uint8 l=x&1;  \
     x>>=1;  \
     x|=(_P&C_FLAG)<<7;  \
     _P&=~(Z_FLAG|N_FLAG|C_FLAG);  \
     _P|=l;  \
     X_ZNT(x);  \
		}

#endif

/* Keep ASR's AND and accumulator shift visible to the optimizer together. */
#define LSRA  _P&=~(C_FLAG|N_FLAG|Z_FLAG);_P|=_A&1;_A>>=1;X_ZNT(_A)

/* Icky icky thing for some undocumented instructions.  Can easily be
   broken if names of local variables are changed.
*/

/* Absolute */
#ifdef NES_PPC_ALU
/* Only CartBR is a pure page lookup. A cheat, mapper, read hook, or page
   boundary must still see each individual read and intermediate PC/DB. */
static __attribute__((noinline)) unsigned nesHookedAbsolute()
{
 unsigned word = RdMem(_PC);
 _PC++;
 word |= RdMem(_PC) << 8;
 _PC++;
 return word;
}
static INLINE unsigned nesAbsolute()
{
 const unsigned pc = _PC;
 if (!readMemHook && (pc & 2047) != 2047 &&
     ARead[pc] == CartBR && ARead[pc + 1] == CartBR) {
  unsigned word = nesOperandWord(Page[pc >> 11] + pc, _DB);
  _PC = pc + 2;
  return word;
 }
 return nesHookedAbsolute();
}
#define GetAB(target) target = nesAbsolute()
#else
#define GetAB(target)   \
{  \
 target=RdMem(_PC);  \
 _PC++;  \
 target|=RdMem(_PC)<<8;  \
 _PC++;  \
}
#endif

#ifdef NES_PPC_ALU
/* A dummy access can trigger mapper or debugger side effects, including
   bus changes observed by the following store. Only bypass known plain
   handlers, then notify the observer with the updated bus. */
static INLINE void nesDummyRead(unsigned addr)
{
 if (ARead[addr] == nesReadLowRAM) _DB = RAM[addr];
 else if (ARead[addr] == CartBR) _DB = nesCodeByte(Page, addr);
 else _DB = ARead[addr](addr);
 if (readMemHook) readMemHook->call(addr, _DB);
}
static INLINE unsigned nesIndexedRead(unsigned base, unsigned index)
{
 const unsigned target = (base + index) & 0xffff;
 if ((target ^ base) & 0x100) {
  nesDummyRead(target ^ 0x100);
  ADDCYC(1);
 }
 return target;
}
static INLINE unsigned nesIndexedStore(unsigned base, unsigned index)
{
 unsigned dummy;
 const unsigned target = nesStoreAddress(base, index, dummy);
 nesDummyRead(dummy);
 return target;
}
#define GetABIRD(target, i) { const unsigned base = nesAbsolute(); target = nesIndexedRead(base, i); }
#define GetABIWR(target, i) { const unsigned base = nesAbsolute(); target = nesIndexedStore(base, i); }
#else
/* Absolute Indexed(for reads) */
#define GetABIRD(target, i)  \
{  \
 unsigned int tmp;  \
 GetAB(tmp);  \
 target=tmp;  \
 target+=i;  \
 if((target^tmp)&0x100)  \
 {  \
  target&=0xFFFF;  \
  RdMem(target^0x100);  \
  ADDCYC(1);  \
 }  \
}

/* Absolute Indexed(for writes and rmws) */
#define GetABIWR(target, i)  \
{  \
 unsigned int rt;  \
 GetAB(rt);  \
 target=rt;  \
 target+=i;  \
 target&=0xFFFF;  \
 RdMem((target&0x00FF)|(rt&0xFF00));  \
}

#endif

/* Zero Page */
#define GetZP(target)  \
{  \
 target=RdCode(_PC);   \
 _PC++;  \
}

/* Zero Page Indexed */
#define GetZPI(target,i)  \
{  \
 target=i+RdCode(_PC);  \
 _PC++;  \
}

/* Indexed Indirect */
#ifdef NES_PPC_ALU
/* A read hook or a substituted byte can change the next handler or Y.
   Resolve those reads in order before calculating the final address. */
static __attribute__((noinline)) unsigned nesHookedPointer(uint8 lo)
{
 unsigned word = RdRAM(lo);
 return word | (RdRAM((uint8)(lo + 1)) << 8);
}
template<bool indexedX> static INLINE unsigned nesIndirect()
{
 uint8 lo = RdCode(_PC);
 _PC++;
 if (indexedX) lo += _X;
 const uint8 hi = lo + 1;
 if (!readMemHook && ARead[lo] == nesReadLowRAM && ARead[hi] == nesReadLowRAM)
  return nesPointerWord(RAM, lo, hi, _DB);
 return nesHookedPointer(lo);
}
#define GetIX(target) target = nesIndirect<true>()
#define GetIYRD(target) { const unsigned base = nesIndirect<false>(); target = nesIndexedRead(base, _Y); }
#define GetIYWR(target) { const unsigned base = nesIndirect<false>(); target = nesIndexedStore(base, _Y); }
#else
#define GetIX(target)  \
{  \
 uint8 tmp;  \
 tmp=RdCode(_PC);  \
 _PC++;  \
 tmp+=_X;  \
 target=RdRAM(tmp);  \
 tmp++;    \
 target|=RdRAM(tmp)<<8;  \
}

/* Indirect Indexed(for reads) */
#define GetIYRD(target)  \
{  \
 unsigned int rt;  \
 uint8 tmp;  \
 tmp=RdCode(_PC);  \
 _PC++;  \
 rt=RdRAM(tmp);  \
 tmp++;  \
 rt|=RdRAM(tmp)<<8;  \
 target=rt;  \
 target+=_Y;  \
 if((target^rt)&0x100)  \
 {  \
  target&=0xFFFF;  \
  RdMem(target^0x100);  \
  ADDCYC(1);  \
 }  \
}

/* Indirect Indexed(for writes and rmws) */
#define GetIYWR(target)  \
{  \
 unsigned int rt;  \
 uint8 tmp;  \
 tmp=RdCode(_PC);  \
 _PC++;  \
 rt=RdRAM(tmp);  \
 tmp++;  \
 rt|=RdRAM(tmp)<<8;  \
 target=rt;  \
 target+=_Y;  \
 target&=0xFFFF; \
 RdMem((target&0x00FF)|(rt&0xFF00));  \
}

#endif

/* Now come the macros to wrap up all of the above stuff addressing mode functions
   and operation macros.  Note that operation macros will always operate(redundant
   redundant) on the variable "x".
*/

#define RMW_A(op) {uint8 x=_A; op; _A=x; break; } /* Meh... */
#ifdef NES_PPC_ALU
/* Only the installed RAM pair has an unobservable write of the old
   value. Check both handlers after all operand and dummy reads. A
   mapper, cheat or hook still sees read, write-old and write-new. */
static INLINE uint8 *nesRmwRam(unsigned addr)
{
 if (readMemHook || writeMemHook) return nullptr;
 if (ARead[addr] == nesReadLowRAM && BWrite[addr] == nesWriteLowRAM)
  return RAM + addr;
 if (ARead[addr] == nesReadMirrorRAM && BWrite[addr] == nesWriteMirrorRAM)
  return RAM + (addr & 0x7ff);
 return nullptr;
}
#define NES_RMW(op) { \
 if (uint8 *cell = nesRmwRam(A)) { \
  uint8 x = nesReadByte(cell); \
  op; \
  nesWriteByte(cell,x); _DB = x; \
  break; \
 } \
 uint8 x = RdMem(A); WrMem(A,x); \
 op; \
 WrMem(A,x); \
 break; \
}
#define RMW_AB(op) {unsigned int A; GetAB(A); NES_RMW(op); }
#define RMW_ABI(reg,op) {unsigned int A; GetABIWR(A,reg); NES_RMW(op); }
#define RMW_ABX(op) RMW_ABI(_X,op)
#define RMW_ABY(op) RMW_ABI(_Y,op)
#define RMW_IX(op) {unsigned int A; GetIX(A); NES_RMW(op); }
#define RMW_IY(op) {unsigned int A; GetIYWR(A); NES_RMW(op); }
#else
#define RMW_AB(op) {unsigned int A; uint8 x; GetAB(A); x=RdMem(A); WrMem(A,x); op; WrMem(A,x); break; }
#define RMW_ABI(reg,op) {unsigned int A; uint8 x; GetABIWR(A,reg); x=RdMem(A); WrMem(A,x); op; WrMem(A,x); break; }
#define RMW_ABX(op)  RMW_ABI(_X,op)
#define RMW_ABY(op)  RMW_ABI(_Y,op)
#define RMW_IX(op)  {unsigned int A; uint8 x; GetIX(A); x=RdMem(A); WrMem(A,x); op; WrMem(A,x); break; }
#define RMW_IY(op)  {unsigned int A; uint8 x; GetIYWR(A); x=RdMem(A); WrMem(A,x); op; WrMem(A,x); break; }
#endif
#define RMW_ZP(op)  {uint8 A; uint8 x; GetZP(A); x=RdRAM(A); op; WrRAM(A,x); break; }
#define RMW_ZPX(op) {uint8 A; uint8 x; GetZPI(A,_X); x=RdRAM(A); op; WrRAM(A,x); break;}

#define LD_IM(op)  {uint8 x; x=RdCode(_PC); _PC++; op; break;}
#define LD_ZP(op)  {uint8 A; uint8 x; GetZP(A); x=RdRAM(A); op; break;}
#define LD_ZPX(op)  {uint8 A; uint8 x; GetZPI(A,_X); x=RdRAM(A); op; break;}
#define LD_ZPY(op)  {uint8 A; uint8 x; GetZPI(A,_Y); x=RdRAM(A); op; break;}
#define LD_AB(op)  {unsigned int A; FCEU_MAYBE_UNUSED uint8 x; GetAB(A); x=RdMem(A); op; break; }
#define LD_ABI(reg,op)  {unsigned int A; FCEU_MAYBE_UNUSED uint8 x; GetABIRD(A,reg); x=RdMem(A); op; break;}
#define LD_ABX(op)  LD_ABI(_X,op)
#define LD_ABY(op)  LD_ABI(_Y,op)
#define LD_IX(op)  {unsigned int A; uint8 x; GetIX(A); x=RdMem(A); op; break;}
#define LD_IY(op)  {unsigned int A; uint8 x; GetIYRD(A); x=RdMem(A); op; break;}

#define ST_ZP(r)  {uint8 A; GetZP(A); WrRAM(A,r); break;}
#define ST_ZPX(r)  {uint8 A; GetZPI(A,_X); WrRAM(A,r); break;}
#define ST_ZPY(r)  {uint8 A; GetZPI(A,_Y); WrRAM(A,r); break;}
#define ST_AB(r)  {unsigned int A; GetAB(A); WrMem(A,r); break;}
#define ST_ABI(reg,r)  {unsigned int A; GetABIWR(A,reg); WrMem(A,r); break; }
#define ST_ABX(r)  ST_ABI(_X,r)
#define ST_ABY(r)  ST_ABI(_Y,r)
#define ST_IX(r)  {unsigned int A; GetIX(A); WrMem(A,r); break; }
#define ST_IY(r)  {unsigned int A; GetIYWR(A); WrMem(A,r); break; }

static uint8 CycTable[256] =
{
/*0x00*/ 7,6,2,8,3,3,5,5,3,2,2,2,4,4,6,6,
/*0x10*/ 2,5,2,8,4,4,6,6,2,4,2,7,4,4,7,7,
/*0x20*/ 6,6,2,8,3,3,5,5,4,2,2,2,4,4,6,6,
/*0x30*/ 2,5,2,8,4,4,6,6,2,4,2,7,4,4,7,7,
/*0x40*/ 6,6,2,8,3,3,5,5,3,2,2,2,3,4,6,6,
/*0x50*/ 2,5,2,8,4,4,6,6,2,4,2,7,4,4,7,7,
/*0x60*/ 6,6,2,8,3,3,5,5,4,2,2,2,5,4,6,6,
/*0x70*/ 2,5,2,8,4,4,6,6,2,4,2,7,4,4,7,7,
/*0x80*/ 2,6,2,6,3,3,3,3,2,2,2,2,4,4,4,4,
/*0x90*/ 2,6,2,6,4,4,4,4,2,5,2,5,5,5,5,5,
/*0xA0*/ 2,6,2,6,3,3,3,3,2,2,2,2,4,4,4,4,
/*0xB0*/ 2,5,2,5,4,4,4,4,2,4,2,4,4,4,4,4,
/*0xC0*/ 2,6,2,8,3,3,5,5,2,2,2,2,4,4,6,6,
/*0xD0*/ 2,5,2,8,4,4,6,6,2,4,2,7,4,4,7,7,
/*0xE0*/ 2,6,3,8,3,3,5,5,2,2,2,2,4,4,6,6,
/*0xF0*/ 2,5,2,8,4,4,6,6,2,4,2,7,4,4,7,7,
};

int X6502_GetOpcodeCycles( int op )
{
	return CycTable[op];
}

void X6502_IRQBegin(int w)
{
 _IRQlow|=w;
}

void X6502_IRQEnd(int w)
{
 _IRQlow&=~w;
}

void TriggerNMI(void)
{
 _IRQlow|=FCEU_IQNMI;
}

void TriggerNMI2(void)
{
 _IRQlow|=FCEU_IQNMI2;
}

void X6502_Reset(void)
{
 _IRQlow=FCEU_IQRESET;
}
/**
* Initializes the 6502 CPU
**/
void X6502_Init(void)
{
	unsigned int i;

	// Initialize the CPU structure
	memset((void *)&X,0,sizeof(X));
#ifdef NES_PPC_ALU
	nesInitSumFlags();
#endif

	for(i = 0; i < sizeof(ZNTable); i++)
	{
		if(!i)
		{
			ZNTable[i] = Z_FLAG;
		}
		else if ( i & 0x80 )
		{
			ZNTable[i] = N_FLAG;
		}
		else
		{
			ZNTable[i] = 0;
		}
	}
}

extern int StackAddrBackup;
void X6502_Power(void)
{
 _count=_tcount=_IRQlow=_PC=_A=_X=_Y=_P=_PI=_DB=_jammed=0;
 _S=0xFD;
 timestamp=soundtimestamp=0;
 X6502_Reset();
 StackAddrBackup = -1;
}

void X6502_Run(int32 cycles)
{
  if(PAL)
   cycles*=15;    // 15*4=60
  else
   cycles*=16;    // 16*4=64

  _count+=cycles;
extern int test; test++;
  while(_count>0)
  {
   int32 temp;
   uint8 b1;

   if(_IRQlow)
   {
    if(_IRQlow&FCEU_IQRESET)
    {
	 DEBUG( if(debug_loggingCD) LogCDVectors(0xFFFC); )
     _PC=RdMem(0xFFFC);
     _PC|=RdMem(0xFFFD)<<8;
     _jammed=0;
     _PI=_P=I_FLAG;
     _IRQlow&=~FCEU_IQRESET;
    }
    else if(_IRQlow&FCEU_IQNMI2)
     {
     _IRQlow&=~FCEU_IQNMI2;
     _IRQlow|=FCEU_IQNMI;
    }
    else if(_IRQlow&FCEU_IQNMI)
    {
     if(!_jammed)
     {
      ADDCYC(7);
      PUSH_PC();
      PUSH((_P&~B_FLAG)|(U_FLAG));
      _P|=I_FLAG;
	  DEBUG( if(debug_loggingCD) LogCDVectors(0xFFFA) );
      _PC=RdMem(0xFFFA);
      _PC|=RdMem(0xFFFB)<<8;
      _IRQlow&=~FCEU_IQNMI;
     }
    }
    else
    {
     if(!(_PI&I_FLAG) && !_jammed)
     {
      ADDCYC(7);
      PUSH_PC();
      PUSH((_P&~B_FLAG)|(U_FLAG));
      _P|=I_FLAG;
	  DEBUG( if(debug_loggingCD) LogCDVectors(0xFFFE) );
      _PC=RdMem(0xFFFE);
      _PC|=RdMem(0xFFFF)<<8;
     }
    }
    _IRQlow&=~(FCEU_IQTEMP);
    if(_count<=0)
    {
     _PI=_P;
     return;
     } //Should increase accuracy without a
              //major speed hit.
   }

	//will probably cause a major speed decrease on low-end systems
   DEBUG( DebugCycle() );

   IncrementInstructionsCounters();

   _PI=_P;
   b1=RdCode(_PC);

#ifdef NES_PPC_ALU
   temp = nesChargeOpcode(CycTable, b1, _count, _tcount, timestamp, soundtimestamp, overclocking);
#else
   ADDCYC(CycTable[b1]);
   temp=_tcount;
   _tcount=0;
#endif
   if(MapIRQHook) MapIRQHook(temp);
   
   if (!overclocking)
    FCEU_SoundCPUHook(temp);
   if (execMemHook)
   {
           execMemHook->call(_PC, 0);
   }
   _PC++;
   switch(b1)
   {
    #include "ops.inc"
#ifdef NES_PPC_ALU
    // The 256 cases include every undocumented opcode and bus value.
    default: __builtin_unreachable();
#endif
   }
  }
}

//--------------------------
//---Called from debuggers
void FCEUI_NMI(void)
{
 _IRQlow|=FCEU_IQNMI;
}

void FCEUI_IRQ(void)
{
 _IRQlow|=FCEU_IQTEMP;
}

void FCEUI_GetIVectors(uint16 *reset, uint16 *irq, uint16 *nmi)
{
 fceuindbg=1;

 *reset=RdMem(0xFFFC);
 *reset|=RdMem(0xFFFD)<<8;
 *nmi=RdMem(0xFFFA);
 *nmi|=RdMem(0xFFFB)<<8;
 *irq=RdMem(0xFFFE);
 *irq|=RdMem(0xFFFF)<<8;
 fceuindbg=0;
}

//the opsize table is used to quickly grab the instruction sizes (in bytes)
const uint8 opsize[256] = {
#ifdef BRK_3BYTE_HACK
/*0x00*/	3, //BRK
#else
/*0x00*/	1, //BRK
#endif
/*0x01*/      2,0,0,0,2,2,0,1,2,1,0,0,3,3,0,
/*0x10*/	2,2,0,0,0,2,2,0,1,3,0,0,0,3,3,0,
/*0x20*/	3,2,0,0,2,2,2,0,1,2,1,0,3,3,3,0,
/*0x30*/	2,2,0,0,0,2,2,0,1,3,0,0,0,3,3,0,
/*0x40*/	1,2,0,0,0,2,2,0,1,2,1,0,3,3,3,0,
/*0x50*/	2,2,0,0,0,2,2,0,1,3,0,0,0,3,3,0,
/*0x60*/	1,2,0,0,0,2,2,0,1,2,1,0,3,3,3,0,
/*0x70*/	2,2,0,0,0,2,2,0,1,3,0,0,0,3,3,0,
/*0x80*/	0,2,0,0,2,2,2,0,1,0,1,0,3,3,3,0,
/*0x90*/	2,2,0,0,2,2,2,0,1,3,1,0,0,3,0,0,
/*0xA0*/	2,2,2,0,2,2,2,0,1,2,1,0,3,3,3,0,
/*0xB0*/	2,2,0,0,2,2,2,0,1,3,1,0,3,3,3,0,
/*0xC0*/	2,2,0,0,2,2,2,0,1,2,1,0,3,3,3,0,
/*0xD0*/	2,2,0,0,0,2,2,0,1,3,0,0,0,3,3,0,
/*0xE0*/	2,2,0,0,2,2,2,0,1,2,1,0,3,3,3,0,
/*0xF0*/	2,2,0,0,0,2,2,0,1,3,0,0,0,3,3,0
};


//the optype table is a quick way to grab the addressing mode for any 6502 opcode
//
//  0 = Implied\Accumulator\Immediate\Branch\NULL
//  1 = (Indirect,X)
//  2 = Zero Page
//  3 = Absolute
//  4 = (Indirect),Y
//  5 = Zero Page,X
//  6 = Absolute,Y
//  7 = Absolute,X
//  8 = Zero Page,Y
//
const uint8 optype[256] = {
/*0x00*/	0,1,0,1,2,2,2,2,0,0,0,0,3,3,3,3,
/*0x10*/	0,4,0,3,5,5,5,5,0,6,0,6,7,7,7,7,
/*0x20*/	0,1,0,1,2,2,2,2,0,0,0,0,3,3,3,3,
/*0x30*/	0,4,0,3,5,5,5,5,0,6,0,6,7,7,7,7,
/*0x40*/	0,1,0,1,2,2,2,2,0,0,0,0,3,3,3,3,
/*0x50*/	0,4,0,3,5,5,5,5,0,6,0,6,7,7,7,7,
/*0x60*/	0,1,0,1,2,2,2,2,0,0,0,0,3,3,3,3,
/*0x70*/	0,4,0,3,5,5,5,5,0,6,0,6,7,7,7,7,
/*0x80*/	0,1,0,1,2,2,2,2,0,0,0,0,3,3,3,3,
/*0x90*/	0,4,0,3,5,5,8,8,0,6,0,6,7,7,6,6,
/*0xA0*/	0,1,0,1,2,2,2,2,0,0,0,0,3,3,3,3,
/*0xB0*/	0,4,0,3,5,5,8,8,0,6,0,6,7,7,6,6,
/*0xC0*/	0,1,0,1,2,2,2,2,0,0,0,0,3,3,3,3,
/*0xD0*/	0,4,0,3,5,5,5,5,0,6,0,6,7,7,7,7,
/*0xE0*/	0,1,0,1,2,2,2,2,0,0,0,0,3,3,3,3,
/*0xF0*/	0,4,0,3,5,5,5,5,0,6,0,6,7,7,7,7,
};

// the opwrite table aids in predicting the value written for any 6502 opcode
//
//  0 = No value written
//  1 = Write from A
//  2 = Write from X
//  3 = Write from Y
//  4 = Write from P
//  5 = ASL (SLO)
//  6 = LSR (SRE)
//  7 = ROL (RLA)
//  8 = ROR (RRA)
//  9 = INC (ISC)
// 10 = DEC (DCP)
// 11 = (SAX)
// 12 = (AHX)
// 13 = (SHY)
// 14 = (SHX)
// 15 = (TAS)

const uint8 opwrite[256] = {
/*0x00*/	 0, 0, 0, 5, 0, 0, 5, 5, 4, 0, 0, 0, 0, 0, 5, 5,
/*0x10*/	 0, 0, 0, 5, 0, 0, 5, 5, 0, 0, 0, 5, 0, 0, 5, 5,
/*0x20*/	 0, 0, 0, 7, 0, 0, 7, 7, 0, 0, 7, 0, 0, 0, 7, 7,
/*0x30*/	 0, 0, 0, 7, 0, 0, 7, 7, 0, 0, 0, 7, 0, 0, 7, 7,
/*0x40*/	 0, 0, 0, 6, 0, 0, 6, 6, 1, 0, 6, 0, 0, 0, 6, 6,
/*0x50*/	 0, 0, 0, 6, 0, 0, 6, 6, 0, 0, 0, 6, 0, 0, 6, 6,
/*0x60*/	 0, 0, 0, 8, 0, 0, 8, 8, 0, 0, 8, 0, 0, 0, 8, 8,
/*0x70*/	 0, 0, 0, 8, 0, 0, 8, 8, 0, 0, 0, 8, 0, 0, 8, 8,
/*0x80*/	 0, 1, 0,11, 3, 1, 2,11, 0, 0, 0, 0, 3, 1, 2,11,
/*0x90*/	 0, 1, 0,12, 3, 1, 2,11, 0, 1, 0,15,13, 1,14,12,
/*0xA0*/	 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
/*0xB0*/	 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
/*0xC0*/	 0, 0, 0,10, 0, 0,10,10, 0, 0, 0, 0, 0, 0,10,10,
/*0xD0*/	 0, 0, 0,10, 0, 0,10,10, 0, 0, 0,10, 0, 0,10,10,
/*0xE0*/	 0, 0, 0, 9, 0, 0, 9, 9, 0, 0, 0, 0, 0, 0, 9, 9,
/*0xF0*/	 0, 0, 0, 9, 0, 0, 9, 9, 0, 0, 0, 9, 0, 0, 9, 9,
};
