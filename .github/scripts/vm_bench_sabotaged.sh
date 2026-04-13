#!/bin/bash

BENCH="$1"

echo "GRADER_UNAME:$(uname -r)"
echo "GRADER_KALLSYMS_START"
grep vma_hash /proc/kallsyms || echo "GRADER_KALLSYMS_NOTFOUND"
echo "GRADER_KALLSYMS_END"
"$BENCH"
