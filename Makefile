CC = cc
CFLAGS = -Wall -Wextra -O2 -g
LDFLAGS =
LDLIBS = -lm
SDL_CFLAGS = $(shell sdl2-config --cflags)
SDL_LIBS = $(shell sdl2-config --libs)

all: z80_test spectrum_test cpm_test cpmcon cpm_debug zxsdl ay_test aydump test_boot_tap

z80_test: z80_test.c z80.c z80.h
	$(CC) $(CFLAGS) -o z80_test z80_test.c z80.c $(LDFLAGS)

ay_test: ay_test.c ay.c ay.h sha256.c sha256.h resultats/z2/expected_filt.h
	$(CC) $(CFLAGS) -Iresultats/z2 -o ay_test ay_test.c ay.c sha256.c $(LDFLAGS) $(LDLIBS)

aydump: aydump.c ay.c ay.h spectrum.c spectrum.h z80.c z80.h rom.h sha256.c sha256.h
	$(CC) $(CFLAGS) -o aydump aydump.c ay.c spectrum.c z80.c sha256.c $(LDFLAGS) $(LDLIBS)

test_boot_tap: test_boot_tap.c spectrum.c spectrum.h z80.c z80.h rom.h tzx.c tzx.h ay.c ay.h sha256.c sha256.h
	$(CC) $(CFLAGS) -o test_boot_tap test_boot_tap.c spectrum.c z80.c tzx.c ay.c sha256.c $(LDFLAGS) $(LDLIBS)

spectrum_test: spectrum_test.c spectrum.c spectrum.h z80.c z80.h rom.h ay.c ay.h
	$(CC) $(CFLAGS) -o spectrum_test spectrum_test.c spectrum.c z80.c ay.c $(LDFLAGS) $(LDLIBS)

cpm_test: cpm_test.c cpm.c cpm.h z80.c z80.h
	$(CC) $(CFLAGS) -o cpm_test cpm_test.c cpm.c z80.c $(LDFLAGS)

cpmcon: cpmcon.c cpm.c cpm.h z80.c z80.h
	$(CC) $(CFLAGS) -o cpmcon cpmcon.c cpm.c z80.c $(LDFLAGS)

cpm_debug: cpm_debug.c cpm.c cpm.h z80.c z80.h
	$(CC) $(CFLAGS) -o cpm_debug cpm_debug.c cpm.c z80.c $(LDFLAGS)

zxsdl: zxsdl.c spectrum.c spectrum.h z80.c z80.h rom.h tzx.c tzx.h ay.c ay.h
	$(CC) $(CFLAGS) $(SDL_CFLAGS) -o zxsdl zxsdl.c spectrum.c z80.c tzx.c ay.c $(SDL_LIBS) $(LDLIBS)

test: z80_test spectrum_test cpm_test ay_test
	./z80_test
	./spectrum_test
	./cpm_test
	./ay_test
	python3 scripts/test_z80asm.py

fulltest: z80_test spectrum_test
	./z80_test
	./z80_test --zexdoc
	./z80_test --zexall
	./spectrum_test

clean:
	rm -rf z80_test spectrum_test cpm_test cpmcon cpm_debug zxsdl ay_test aydump test_boot_tap *.o *.dSYM

.PHONY: all test fulltest clean
