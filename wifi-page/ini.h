#ifndef INI_H
#define INI_H
/* Returns the number after key in [section], or -1. */
int ini_get(const char *text, const char *section, const char *key);
/* Returns a new malloc'd text with key=value set in [section], everything else kept. */
char *ini_set(const char *text, const char *section, const char *key, int value);
#endif
