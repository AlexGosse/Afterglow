P=powerpc-linux-gnu-
CFLAGS=-mcpu=750 -m32 -mbig-endian -mhard-float -msdata=none -fno-pic -fno-pie -ffreestanding -fno-builtin -fno-stack-protector -fno-asynchronous-unwind-tables -fcommon -O2 -fno-tree-loop-distribute-patterns -ffunction-sections -Wall -Wextra -DLACKS_SYS_TYPES_H -DGUMBOOT
O=realmode.o crt0.o main.o ui.o exception.o exception_2200.o string.o sync.o time.o printf.o ipc.o mini_ipc.o diskio.o video_low.o gecko.o art.o art_name.o fatfs/ff.o fatfs/ffunicode.o
menu.elf: $(O) menu.ld
	$(P)gcc -m32 -no-pie -static -nostdlib -n -Wl,-T,menu.ld -Wl,--gc-sections -Wl,--build-id=none -Wl,-z,noexecstack $(O) -lgcc -o $@
	$(P)strip $@
ui.o art.o: art.h
ui.o art_name.o: art_name.h
art_name.h art_name.S &: art_name.py wait_logo.png
	python3 art_name.py wait_logo.png
art.h art.S &: art.py
	python3 art.py
%.o: %.S
	$(P)gcc $(CFLAGS) -c $< -o $@
%.o: %.c
	$(P)gcc $(CFLAGS) -c $< -o $@
clean:
	rm -f *.o fatfs/*.o *.yuv art.S art.h art_name.S art_name.h menu.elf
.PHONY: clean
