#!/bin/bash

BENCH="$1"

echo "GRADER_UNAME:$(uname -r)"
"$BENCH"
