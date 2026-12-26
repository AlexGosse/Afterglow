#ifndef UNDO_H
#define UNDO_H
#define FILES 15             /* the same list as in the start menu (up_undo.h): new ones only at the end */
#define AI_FILES 8           /* the first ones: only those may a change by the AI replace */
extern const char *const allowed[FILES];
int exists(const char *path);
int file_sum(const char *path, char hex[65], int *size);
int undo_repair(void);                              /* puts a program back if the power went out while it was being replaced */
int undo_job(void);                                 /* the number of the change that is on the card, or 0 */
const char *undo_last(int *bad);                    /* brings the version from before back; returns what to tell the person */
int undo_swap(int job, int count, const int *part, const int *size, char sum[][65]); /* the new programs lie beside the old ones as .new */
#endif
