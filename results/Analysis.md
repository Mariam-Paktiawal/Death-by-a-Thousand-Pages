# Benchmark Analysis

## Timing Benchmarks

The synthetic benchmark results across the three kernels (5.15 stock, 5.15 sabotaged, and 6.8 Maple Tree) show clear differences in VMA-related operations such as mmap, munmap, and fork.

The 5.15 stock kernel provides the baseline performance. It uses the red-black tree (mm_rb) for VMA management, so find_vma, insertion, and removal operations are logarithmic and do not require extra metadata updates beyond the VMA structure itself.

The sabotaged kernel is consistently slower across almost all operations, with the largest slowdown appearing in:

large mmap allocations

munmap of large regions

fork operations

This happens because every VMA is additionally broken into fixed 64 KB chunks, and each chunk requires:

allocating a vma_hash_entry

inserting it into a hash bucket

later removing it during VMA changes

So instead of one metadata operation per VMA, the kernel performs many operations per VMA proportional to memory size.

This is why large mappings are disproportionately slower:
a 10 MB mapping generates ~160 chunks, so every VMA operation becomes ~160 hash operations instead of 1.

The fork+exec benchmark shows a major slowdown in the sabotaged kernel because fork() duplicates the process memory map, triggering repeated VMA setup and hash population, significantly increasing both CPU time and allocator pressure.

The 6.8 Maple Tree kernel performs very close to the 5.15 stock kernel. This confirms that replacing the RB-tree with a modern Maple Tree does not introduce pathological overhead, since it avoids per-chunk metadata expansion.

## Memory Observations

From the slab analysis in Part 12 (slabtop and /proc/slabinfo), the sabotaged kernel shows a major increase in memory usage for the kmalloc-32 slab cache.

When creating 200 mappings of 10 MB each, the kmalloc-32 active object count increases by approximately 30,000+ objects.

This matches the expected calculation:

Each 10 MB VMA ≈ 160 chunks (10 MB / 64 KB)

200 VMAs × 160 chunks ≈ 32,000 hash entries

Since each vma_hash_entry is allocated using kmalloc, they all come from the kmalloc-32 slab cache, causing visible growth.

In contrast, the 5.15 stock kernel shows no such increase in kmalloc-32 because it does not allocate per-chunk metadata. It only stores one vm_area_struct per mapping, so memory usage grows linearly with number of VMAs, not their size.

This confirms that the sabotage introduces O(VMA size) memory overhead instead of O(number of VMAs).

## Maple Tree Comparison

The 6.8 Maple Tree kernel performs similarly to the 5.15 stock kernel because both use efficient range-based data structures to represent VMAs.

Although the underlying structure differs (Maple Tree vs RB-tree), both:

store VMAs as ranges, not per-page or per-chunk entries

avoid per-chunk allocation overhead

maintain balanced-tree or range-indexed lookups

This explains why performance remains stable and does not degrade with large mappings.

A key point is that minor differences in microbenchmarks do not indicate a design problem. Maple Tree is optimized for modern workloads and improves cache locality and concurrency compared to RB-tree, even if some individual operations may look similar in timing.

## Conclusion

The memory probe (/proc/slabinfo) is the most revealing tool for identifying the failure mode.

While timing benchmarks show slowdown, slab analysis directly exposes the root cause:
a massive increase in kmalloc-32 objects caused by per-chunk hash entries.

This clearly shows that the sabotaged design introduces unnecessary per-64KB metadata overhead, making memory and performance scale poorly with large mappings.

In contrast, both the stock 5.15 kernel and the 6.8 Maple Tree kernel avoid this issue by representing VMAs as ranges rather than chunk-based hash entries.

