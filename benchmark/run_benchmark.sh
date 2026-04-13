#!/usr/bin/env bash
#
# run_benchmark.sh: run Project 3 performance benchmarks inside the VM.
#
# Runs the synthetic VMA benchmark and the fork+exec benchmark. All
# output goes to stdout in sections delimited by markers, so the host
# can capture it with a simple redirect.
#
# The memory probe (memory_probe.sh) is run separately so it can use
# a multi-vCPU VM for accurate slab accounting.
#
# Usage:
#   ./run_benchmark.sh <label>
#

set -euo pipefail

LABEL="${1:?Usage: $0 <label>}"
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"

echo "=== SYNTHETIC ===" >&2
echo "=== SYNTHETIC ==="
"$SCRIPT_DIR/vma_bench" "$LABEL"

echo "=== FORK_EXEC ===" >&2
echo "=== FORK_EXEC ==="
echo "op,count,time_us"
"$SCRIPT_DIR/fork_loop" 200

echo "Benchmarks complete." >&2
