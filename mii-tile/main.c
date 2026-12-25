/* Create a Mii: opens the Mii Channel that is installed on this Wii. Reads only; nothing is written anywhere.
 * Leaving the channel ends in the Wii Menu, as always. GPL v2 or later. */
#include <gccore.h>
#include <ogc/es.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
#include <ogc/lwp_watchdog.h>
#include <wiiuse/wpad.h>

/* all regions, and Korea */
static const u64 titles[] = { 0x0001000248414341ULL, 0x000100024841434BULL };

static volatile bool tapped = false;	/* the console's power button leads back as well */

static void power(void)
{
	tapped = true;
}

static void start(u64 title)
{
	static tikview view[4] ATTRIBUTE_ALIGN(32);
	u32 views = 0;
	if (ES_GetNumTicketViews(title, &views) < 0 || views == 0 || views > 4 || ES_GetTicketViews(title, view, views) < 0)
		return;
	ES_LaunchTitle(title, &view[0]);
}

int main(void)
{
	static GXRModeObj wide;
	GXRModeObj *mode = &wide;
	void *picture;
	u64 from;
	u32 i;

	VIDEO_Init();
	VIDEO_SetBlack(true);
	VIDEO_Flush();
	for (i = 0; i < sizeof(titles) / sizeof(titles[0]); i++)
		start(titles[i]);

	/* still here: this Wii doesn't have it */
	wide = *VIDEO_GetPreferredMode(NULL);	/* as wide as the signal, like Afterglow */
	wide.viWidth = VI_MAX_WIDTH_NTSC;
	wide.viXOrigin = 0;
	picture = MEM_K0_TO_K1(SYS_AllocateFramebuffer(mode));
	CON_Init(picture, 40, 60, mode->fbWidth - 80, mode->xfbHeight - 120, mode->fbWidth * VI_DISPLAY_PIX_SZ);
	VIDEO_Configure(mode);
	VIDEO_ClearFrameBuffer(mode, picture, COLOR_BLACK);
	VIDEO_SetNextFramebuffer(picture);
	VIDEO_SetBlack(false);
	VIDEO_Flush();
	printf("\n\n  The Mii Channel could not be opened on this Wii.\n\n  Press any button to go back.");
	SYS_SetPowerCallback(power);
	PAD_Init();
	WPAD_Init();
	for (from = gettime(); ticks_to_secs(gettime() - from) < 20 && !tapped;)
	{
		PAD_ScanPads();
		WPAD_ScanPads();
		if (PAD_ButtonsDown(0) || PAD_ButtonsDown(1) || PAD_ButtonsDown(2) || PAD_ButtonsDown(3) || WPAD_ButtonsDown(0))
			break;
		VIDEO_WaitVSync();
	}
	WPAD_Shutdown();
	start(0x0001000144574641ULL);	/* Afterglow's channel, DWFA */
	SYS_ResetSystem(SYS_RETURNTOMENU, 0, 0);
	return 0;
}
