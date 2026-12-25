/* the six sound effects, as they are */
	.section .rodata
	.macro effect name
	.balign 4
	.global \name\()_agsnd, \name\()_agsnd_end
\name\()_agsnd:
	.incbin "sounds/\name\().agsnd"
\name\()_agsnd_end:
	.endm
	effect move
	effect pick
	effect back
	effect error
	effect wake
	effect start
