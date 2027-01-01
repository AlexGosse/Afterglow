n64_SRC := n64.c rom_order.S cartridge.S dynacache.S register_pool.S register_fp.S register_gpr.S recompile_pass.S recompile_alu.S recompile_cop1.S recompile_mem.S recompile_flow.S store_watch.S guest_clock.S arithmetic.S dispatch.S dynawrap.S dynamem.S io.S residuals.S mixer.S audio_commands.S naudio_commands.S nead_commands.S musyx_mix.S mp3_window.S mp3_transform.S \
	$(addprefix glN64_GX/,tmem.S framebuffer_write.S fb_cache.S texture_index.S texture_evict.S depth.S display_list.S rdp.S vertices.S lights.S geometry.S movemem.S gbi_commands.S modes.S flow.S material.S triangle.S hash.S) \
	$(addprefix main/,gamehacks.c) \
	$(addprefix r4300/,r4300.c exception.c Invalid_Code.c Recomp-Cache-Heap.c interupt.c recomp.c pure_interp.c tables.c) \
	$(addprefix r4300/ppc/,MIPS-to-PPC.c Recompile.c Wrappers.c FuncTree.c Register-Cache.c) \
	$(addprefix gc_memory/,tlb.c memory.c dma.c pif.c n64_cic_nus_6105.c flashram.c) \
	$(patsubst n64/%,%,$(wildcard n64/rsp_hle/*.c n64/glN64_GX/*.cpp))
n64_FLAGS := -DGLN64_GX -D__LINUX__ -D__GX__ -DRELEASE -DUSE_RECOMP_CACHE -DPPC_DYNAREC -DFASTMEM -DFASTMEM_HOT_NOFLUSH -DNO_ASM \
	-DWII -include n64/n64.h -In64 -fno-toplevel-reorder -fdata-sections
n64_CONLY := -std=gnu11 -fgnu89-inline -Wno-multichar -Wno-implicit-function-declaration -Wno-incompatible-pointer-types -Wno-int-conversion
