#pragma once

// ARM C represents carry for addition and no-borrow for subtraction.
// PowerPC CA has that same polarity. Keep CA production/consumption
// inside one asm statement to avoid intervening XER updates.
template<bool Subtract, bool WithCarry = false, bool SetFlags = true>
static inline u32 armArithmeticPpc(u32 lhs, u32 rhs, bool writesPc = false)
{
	u32 result, carry;
	if (!SetFlags) {
		// Non-S instructions need neither the CA readback nor the NZV tests.
		if (!WithCarry)
			return Subtract ? lhs - rhs : lhs + rhs;
		if (Subtract)
			__asm__("addic %0,%3,-1\n\t"
			        "subfe %0,%2,%1"
			        : "=&r"(result) : "r"(lhs), "r"(rhs), "r"(gbaFlags.C) : "xer");
		else
			__asm__("addic %0,%3,-1\n\t"
			        "adde %0,%1,%2"
			        : "=&r"(result) : "r"(lhs), "r"(rhs), "r"(gbaFlags.C) : "xer");
		return result;
	}
	if (WithCarry) {
		if (Subtract)
			__asm__("addic %1,%4,-1\n\t"
			        "subfe %0,%3,%2\n\t"
			        "li %1,0\n\t"
			        "addze %1,%1"
			        : "=r"(result), "=&r"(carry)
			        : "r"(lhs), "r"(rhs), "r"(gbaFlags.C) : "xer");
		else
			__asm__("addic %1,%4,-1\n\t"
			        "adde %0,%2,%3\n\t"
			        "li %1,0\n\t"
			        "addze %1,%1"
			        : "=r"(result), "=&r"(carry)
			        : "r"(lhs), "r"(rhs), "r"(gbaFlags.C) : "xer");
	} else {
		if (Subtract)
			__asm__("subfc %0,%3,%2\n\t"
			        "li %1,0\n\t"
			        "addze %1,%1"
			        : "=r"(result), "=r"(carry) : "r"(lhs), "r"(rhs) : "xer");
		else
			__asm__("addc %0,%2,%3\n\t"
			        "li %1,0\n\t"
			        "addze %1,%1"
			        : "=r"(result), "=r"(carry) : "r"(lhs), "r"(rhs) : "xer");
	}
	if (!writesPc) {
		gbaFlags.C = carry;
		gbaFlags.V = ((lhs ^ result) & (Subtract ? lhs ^ rhs : rhs ^ result)) >> 31;
		gbaFlags.Z = result == 0;
		gbaFlags.N = result >> 31;
	}
	return result;
}
