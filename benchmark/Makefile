CC      = gcc
CFLAGS  = -Wall -Wextra -O2
TARGETS = vma_bench fork_loop

all: $(TARGETS)

vma_bench: vma_bench.c
	$(CC) $(CFLAGS) -o $@ $<

fork_loop: fork_loop.c
	$(CC) $(CFLAGS) -o $@ $<

clean:
	rm -f $(TARGETS)
	rm -rf __pycache__

.PHONY: all clean
