/* C names for just the handlers and state setters used by gbi_commands.S. */
#ifndef AG_GBI_ABI_H
#define AG_GBI_ABI_H
#if defined(__powerpc__) && !defined(AFTERGLOW_PORTABLE) && !defined(DEBUG)
#define AG_GBI_PPC 1
#define AG_GBI_API extern "C"
#else
#define AG_GBI_API
#endif
#if defined(AG_GBI_PPC) && defined(__GX__) && defined(_BIG_ENDIAN)
#define AG_MODES_PPC 1
#define AG_MODE_API extern "C"
#else
#define AG_MODE_API
#endif
#if defined(AG_GBI_PPC) && !defined(RSPTHREAD)
#define AG_FLOW_PPC 1
#define AG_FLOW_API extern "C"
#else
#define AG_FLOW_API
#endif
#endif
