#!/usr/bin/env bash
#
# memory_probe.sh: hold many anonymous mappings open long enough to sample
# kernel slab usage from inside the guest.
#
# Usage:
#   ./memory_probe.sh [maps] [size_mb] [hold_sec]
#

set -euo pipefail

MAPS="${1:-200}"
SIZE_MB="${2:-10}"
HOLD_SEC="${3:-12}"

READY="/tmp/memory_probe_ready"
rm -f "$READY"

sample() {
	local phase="$1"
	awk -v phase="$phase" '
		BEGIN {
			kmalloc_32 = 0;
			vm_area_struct = 0;
			maple_node = 0;
		}
		$1 == "kmalloc-32" {
			kmalloc_32 = $2;
		}
		$1 == "vm_area_struct" {
			vm_area_struct = $2;
		}
		$1 == "maple_node" {
			maple_node = $2;
		}
		END {
			printf "%s,%d,%d,%d\n", phase, kmalloc_32, vm_area_struct, maple_node;
		}
	' /proc/slabinfo
}

echo "=== MEMORY_PROBE ==="
echo "phase,kmalloc_32,vm_area_struct,maple_node"
sample base

python3 - "$MAPS" "$SIZE_MB" "$HOLD_SEC" "$READY" <<'PY' &
import mmap
import sys
import time

maps = int(sys.argv[1])
size_mb = int(sys.argv[2])
hold_sec = int(sys.argv[3])
ready_path = sys.argv[4]
size = size_mb * 1024 * 1024

regions = []
for _ in range(maps):
    region = mmap.mmap(-1, size, access=mmap.ACCESS_WRITE)
    region[0:1] = b"x"
    regions.append(region)

open(ready_path, "w").close()
time.sleep(hold_sec)
PY
child="$!"

while [ ! -f "$READY" ] && kill -0 "$child" 2>/dev/null; do
	sleep 0.5
done
sleep 1
sample peak

wait "$child"
sample after
