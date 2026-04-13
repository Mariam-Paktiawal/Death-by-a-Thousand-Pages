#!/bin/bash
#
# vm_grader.sh: sanity-check VMA hash lookup correctness.
#
# Exercises:
#   - mmap of multiple anonymous ranges
#   - page touches (find_vma on faults)
#   - mprotect on a subrange (__vma_adjust split/merge path)
#   - partial munmap creating a hole
#   - MAP_FIXED remap into that hole
#   - fork with copy-on-write verification
#

set -euo pipefail

cat > /tmp/vma_grader.c <<'EOF'
#define _GNU_SOURCE
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/wait.h>
#include <unistd.h>

static void fail(const char *what)
{
	perror(what);
	exit(1);
}

static void expect(int cond, const char *msg)
{
	if (!cond) {
		fprintf(stderr, "FAIL: %s\n", msg);
		exit(1);
	}
}

int main(void)
{
	size_t page = sysconf(_SC_PAGESIZE);
	size_t len = 32 * page;
	unsigned char *region;
	unsigned char *hole;
	unsigned char *extra;
	pid_t pid;
	int status;

	region = mmap(NULL, len, PROT_READ | PROT_WRITE,
		      MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
	if (region == MAP_FAILED)
		fail("mmap region");

	for (size_t i = 0; i < len / page; i++)
		region[i * page] = (unsigned char) i;

	if (mprotect(region + 8 * page, 4 * page, PROT_READ) < 0)
		fail("mprotect read-only");
	if (mprotect(region + 8 * page, 4 * page, PROT_READ | PROT_WRITE) < 0)
		fail("mprotect read-write");

	if (munmap(region + 12 * page, 4 * page) < 0)
		fail("munmap hole");

	hole = mmap(region + 12 * page, 4 * page, PROT_READ | PROT_WRITE,
		    MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED, -1, 0);
	if (hole == MAP_FAILED)
		fail("mmap hole");
	memset(hole, 0x5a, 4 * page);

	extra = mmap(NULL, 4 * page, PROT_READ | PROT_WRITE,
		     MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
	if (extra == MAP_FAILED)
		fail("mmap extra");
	memset(extra, 0x11, 4 * page);

	pid = fork();
	if (pid < 0)
		fail("fork");
	if (pid == 0) {
		for (size_t i = 0; i < 12; i++)
			expect(region[i * page] == (unsigned char) i,
			       "child saw wrong byte in original region");
		expect(hole[0] == 0x5a, "child saw wrong byte in remapped hole");
		expect(extra[0] == 0x11, "child saw wrong byte in extra mapping");

		region[9 * page] = 0x33;
		hole[0] = 0x44;
		extra[0] = 0x55;
		_exit(0);
	}

	if (waitpid(pid, &status, 0) < 0)
		fail("waitpid");
	expect(WIFEXITED(status) && WEXITSTATUS(status) == 0,
	       "child exited with failure");

	for (size_t i = 0; i < 12; i++)
		expect(region[i * page] == (unsigned char) i,
		       "parent data changed after fork");
	expect(hole[0] == 0x5a, "parent hole mapping changed after fork");
	expect(extra[0] == 0x11, "parent extra mapping changed after fork");

	if (munmap(region, 12 * page) < 0)
		fail("munmap left");
	if (munmap(hole, 4 * page) < 0)
		fail("munmap hole final");
	if (munmap(region + 16 * page, len - 16 * page) < 0)
		fail("munmap right");
	if (munmap(extra, 4 * page) < 0)
		fail("munmap extra");

	puts("GRADER_SANITY_PASS");
	return 0;
}
EOF

gcc -O2 -Wall -Wextra -o /tmp/vma_grader /tmp/vma_grader.c
/tmp/vma_grader
