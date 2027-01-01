/*
	mini_ipc.c -- public PowerPC-side interface to mini.  Part of the
	BootMii project.

Copyright (C) 2009			Andre Heider "dhewg" <dhewg@wiibrew.org>
Copyright (C) 2009			Haxx Enterprises <bushing@gmail.com>
Copyright (C) 2009			John Kelley <wiidev@kelley.ca>
Copyright (C) 2008, 2009	Sven Peter <svenpeter@gmail.com>

# This code is licensed to you under the terms of the GNU GPL, version 2;
# see file COPYING or http://www.gnu.org/licenses/old-licenses/gpl-2.0.txt
*/

#include "powerpc.h"
#include "ipc.h"
#include "mini_ipc.h"
#include "string.h"

int ipc_powerpc_boot(const void *addr, u32 len)
{
	ipc_request *req;

	sync_after_write(addr, len);
	req =  ipc_exchange(IPC_PPC_BOOT, 3, 0, virt_to_phys(addr), len);
	return req->args[0];
}

u32 boot2_run(u32 hi, u32 lo)
{
	ipc_request * req;
	req =  ipc_exchange(IPC_BOOT2_RUN, 2, hi, lo);
	return req->args[0];
}

int sd_mount(void)
{
	return ipc_exchange(IPC_SDMMC_ACK, 0)->args[0];
}

int sd_get_state(void)
{
	return ipc_exchange(IPC_SDMMC_STATE, 0)->args[0];
}

int sd_read(u32 start_block, u32 blk_cnt, void *buffer)
{
	int retval;
	sync_before_read(buffer, blk_cnt * 512);
	retval = ipc_exchange(IPC_SDMMC_READ, 3, start_block, blk_cnt, virt_to_phys(buffer))->args[0];
	return retval;
}

int sd_write(u32 start_block, u32 blk_cnt, const void *buffer)
{
	int retval;
	sync_after_write(buffer, blk_cnt * 512);
	retval = ipc_exchange(IPC_SDMMC_WRITE, 3, start_block, blk_cnt, virt_to_phys(buffer))->args[0];

	return retval;
}

u32 sd_getsize(void)
{
	return ipc_exchange(IPC_SDMMC_SIZE, 0)->args[0];
}

