#!/usr/bin/env bash
#
# build_probe.sh: run the Project 3 draft real-workload benchmark inside
# the VM and print timing plus peak slab pressure to stdout.
#
# Usage:
#   ./build_probe.sh <kernel_tree>
#
# <kernel_tree> should be a clean source tree intended for O= out-of-tree
# builds. If the source tree has already been built in-tree, Kbuild may reject
# this setup and you should benchmark a fresh checkout instead.
#

set -euo pipefail

TREE="${1:?Usage: $0 <kernel_tree>}"
BUILD="/tmp/project3-build-$$"
SLAB="/tmp/project3-build-slab.csv"
TIMECSV="/tmp/project3-build-time.csv"

rm -rf "$BUILD" "$SLAB" "$TIMECSV"
mkdir -p "$BUILD"
cp "$TREE/.config" "$BUILD/.config"

make -C "$TREE" O="$BUILD" olddefconfig prepare scripts > /dev/null

/usr/bin/time -f 'real_sec,%e\nuser_sec,%U\nsys_sec,%S' \
	-o "$TIMECSV" \
	make -C "$TREE" O="$BUILD" -j1 mm/ > /dev/null &
MAKEPID=$!

while kill -0 "$MAKEPID" 2>/dev/null; do
	kmalloc_32="$(awk '$1 == "kmalloc-32" { print $2; found = 1 } END { if (!found) print 0 }' /proc/slabinfo)"
	vm_area_struct="$(awk '$1 == "vm_area_struct" { print $2; found = 1 } END { if (!found) print 0 }' /proc/slabinfo)"
	printf '%s,%s\n' "$kmalloc_32" "$vm_area_struct" >> "$SLAB"
	sleep 1
done

wait "$MAKEPID"

echo BUILD_TIME_START
cat "$TIMECSV"
echo BUILD_TIME_END

awk -F, 'BEGIN { km = 0; vm = 0 } { if ($1 > km) km = $1; if ($2 > vm) vm = $2 } END { printf "kmalloc_32_peak,%d\nvm_area_struct_peak,%d\n", km, vm }' "$SLAB"

rm -rf "$BUILD"
