# The engines and their licences

| Folder | From | Licence |
|---|---|---|
| nes | FCEUX, as in FCE Ultra GX | GPL v2 or later (COPYING) |
| gba | VBA-M, as in Visual Boy Advance GX (dea44f4) | GPL v2 or later (COPYING) |
| snes | Afterglow's own (snes/engine.c and what it includes) | GPL v2 (COPYING). The DSP-1's arithmetic (dsp1.h) is from ZSNES, GPL v2; the rest may also be used under any later version. Written with the help of LakeSnes (MIT) and ares (ISC), see snes/THANKS.md |
| n64 | Wii64 (emukidid, a3fb91b): Mupen64's recompiler for the Wii, glN64_GX, Mupen64Plus's sound (rsp_hle) | GPL v2 (COPYING) |

The N64 engine doesn't carry Wii64's name or pictures. Its file vm/wii_vm.c, which has no licence for others, was
replaced by n64/n64.c (big games are read in pieces from the card).

Until update 20 the SNES engine was Snes9x, whose licence forbids commercial use. None of it is in here any more, so builds with all four engines
may be handed out under the GPL, together with their sources. (The old program Snes9x GX, which may still be on a card, keeps its own licence.)
