#ifndef _guid_h_
#define _guid_h_

#include <string>
#include "../types.h"
#include "valuearray.h"

struct FCEU_Guid : public ValueArray<uint8,16>
{
	std::string toString();
	static uint8 hexToByte(char** ptrptr);
	void scan(std::string& str);
};


#endif
