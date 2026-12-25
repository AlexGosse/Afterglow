/* The connection to the helper on the computer: finds it, logs in, carries the conversation, installs and undoes changes. */
#ifndef LINK_H
#define LINK_H
#include "../undo.h"
#define MSGS 40
#define MSG_LEN 700
#define QR_MAX 45
enum { L_START, L_NO_WIFI, L_LOOKING, L_CODE, L_JOINING, L_READY };
enum { T_MISSING, T_OUT, T_IN, T_WAITING };         /* an assistant: not installed, signed out, signed in, sign-in under way */
enum { J_IDLE, J_WORKING, J_READY };
typedef struct { int id; char who; char text[MSG_LEN]; } Msg; /* who: u the person, a the assistant, i the helper */
typedef struct {
	int state, tool, have[2], job, job_id, nfiles, nmsg, changed; /* job_id below 0: back to the version from before */
	int installing, percent;
	char pc[40], code[8], note[120], job_title[80], files[FILES][32], result[120];
	int result_bad;
	int qr_size; char qr_title[64], qr_line[2][64]; unsigned char qr[QR_MAX][QR_MAX];
	Msg msg[MSGS];
} Link;
extern Link link_now;                                /* only between link_lock and link_unlock */
void link_lock(void); void link_unlock(void);
int link_start(void);
void link_send(const char *line);                   /* one line for the helper */
void link_install(void); void link_forget(void);
int link_busy(void);                                /* 1 while files on the card are being changed */
void link_stop(void);
#endif
