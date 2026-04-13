COM 274, Linux Kernel Internals: Data Structures for Open Computing
===================================================================
# Project #3: Death by a Thousand Pages

![RB-Tree vs Hash Index](.github/assets/title_card.png)

[Sergei Prokofov's](https://raw.githubusercontent.com/rachmiroff/images/refs/heads/main/auca/com-274/spring-2026/ll-project/proc.jpg) [second](https://github.com/toksaitov/fbr-project) sabotage was even worse than his first. Replacing ext4's buddy bitmap with a sorted linked list of free extents only hurt heavily fragmented filesystems, and under sparse fragmentation the list actually _outperformed_ the bitmap by skipping large allocated regions in a single pointer chase. The "sabotage" accidentally made certain workloads faster. Sergei needed a target where the overhead could not be accidentally beneficial, a tighter loop that every single process on the system passes through on every `mmap`, `munmap`, `fork`, and page fault. He needed the virtual memory subsystem.

Every Linux process has a `struct mm_struct` that describes its virtual address space. Inside that structure, the kernel tracks every mapped region, each stack, heap, shared library, or anonymous mapping, as a `struct vm_area_struct` (VMA). These VMAs are organized in a [red-black tree](https://en.wikipedia.org/wiki/Red%E2%80%93black_tree) (`mm->mm_rb`) that allows `find_vma()` to locate the VMA containing a given address in _O(log n)_ time. A supplementary `vmacache` makes repeated lookups to the same VMA nearly free. The tree is compact: each VMA carries a single `rb_node`, and insertions and deletions are _O(log n)_.

Sergei's plan: add a redundant hash index alongside the tree. For every VMA, he inserts one hash entry per 64 KB chunk of address space covered by that VMA. He pitches it as an optimization: "The tree is _O(log n)_. A hash lookup is _O(1)_. Let us add a direct index for `find_vma()` and simplify the fast path." The sales pitch is not implausible. A single hash probe to find the right VMA is genuinely faster than walking four or five tree levels, and the vmacache already demonstrates the value of a fast lookup shortcut.

But the pitch hides the cost. A 4 KB VMA needs one hash entry. A 10 MB VMA needs 160. A `fork()` must duplicate every hash entry in the parent's address space. A `munmap()` must remove them all. A `mprotect()` that splits a VMA must remove old entries and reinsert new ones. Every _O(log n)_ tree mutation becomes _O(mapped size / 64 KB)_ hash maintenance. On a process with 100 MB of mappings (a modest browser tab), the hash index carries over 1500 entries per process. Memory usage grows with mapped size rather than VMA count. How bad is this in practice? That is what you will measure.

Your mission is to implement Sergei's hash index sabotage. Add a per-process chunk hash table for `find_vma()`, hidden behind a `CONFIG_VMA_HASH_LOOKUP` kernel configuration option. The authoritative red-black tree remains intact so the kernel stays correct. Build both the stock kernel and the sabotaged kernel on Linux 5.15. Then compare both against a stock Linux 6.8 kernel, which replaced the red-black tree with a [Maple Tree](https://docs.kernel.org/core-api/maple_tree.html), a modern B-tree variant designed for exactly this workload. Measure the damage. Produce the evidence.

In this work, you will

* Learn how the Linux kernel represents virtual memory areas (VMAs) and organizes them per-process.
* Learn how `find_vma()` uses an RB-tree and `vmacache` for fast address lookup.
* Understand why a secondary hash index is expensive to maintain despite offering _O(1)_ point queries.
* Understand how data structure maintenance cost, not just lookup cost, determines real-world performance.
* Learn to modify the `mm` subsystem behind a kernel configuration option.
* Learn to use `slabtop` and `/proc/slabinfo` for kernel slab memory analysis.
* Learn to benchmark kernel performance with synthetic workloads and slab memory probes.
* Compare two generations of kernel VMA management: the 5.15 RB-tree and the 6.8 Maple Tree.

## Required Tools

All tools are pre-installed on the course server. You will need:

* An SSH client to connect to the [server](https://github.com/auca/com.274/blob/main/Other/Development_Environment.md).

## What to Do

Follow the detailed step-by-step instructions in the [Instructions.md](Instructions.md) file. The goal is to:

1. Complete the provided VMA hash index skeleton for the Linux kernel.
2. Add a `CONFIG_VMA_HASH_LOOKUP` option to the kernel.
3. Modify the kernel's VMA management paths to maintain the hash index when the option is enabled.
4. Build both the stock kernel (option disabled) and the sabotaged kernel (option enabled) on Linux 5.15.
5. Build a stock Linux 6.8 kernel for the Maple Tree comparison.
6. Run benchmarks on all three kernels and produce a performance comparison.

### What to Submit

Place the following files in your project repository:

* `kernel/vma_hash.h`: your completed VMA hash index header file.
* `kernel/vma_hash.c`: your completed VMA hash index implementation.
* `kernel/changes.patch`: a unified diff of all modifications to existing kernel files, generated with `git diff`.
* `results/synthetic_results.csv`: three-way synthetic benchmark comparison.
* `results/fork_exec_comparison.csv`: `fork`+`exec` timing comparison.
* `results/memory_probe_summary.csv`: slab memory usage comparison.
* `results/memory.png`: a slab memory usage comparison chart for all three kernels.
* `results/performance.png`: a performance comparison chart for all three kernels.
* `results/Analysis.md`: your written analysis of the benchmark results.

Commit and push your changes. Then check the GitHub Actions page to confirm that your commit passes the automated grader checks. Before the deadline, submit a URL pointing to a successful commit on GitHub to the course [LMS](https://ecourse.auca.kg/course/view.php?id=7222) (e-Courses). Remember that passing the GitHub Actions check alone is not enough to earn your points. You must also submit proof in the form of a URL pointing to the commit that passes these checks. The URL must include the commit hash, which serves as cryptographic proof that the repository history was not changed after the deadline. Aside from following the correct submission procedures, your code, patches to the kernel, benchmarking results, and the diagrams must all be correct.

## Deadline

Refer to the course [LMS](https://ecourse.auca.kg/course/view.php?id=7222) for information about the deadline.

## Additional Information

### Web Resources

* [Linux Cross Reference (5.15)](https://elixir.bootlin.com/linux/v5.15/source)
* [Linux Cross Reference (6.8)](https://elixir.bootlin.com/linux/v6.8/source)
* [Lists in Linux](https://docs.kernel.org/core-api/list.html)
* [Red-Black Tree Documentation](https://docs.kernel.org/core-api/rbtree.html)
* [Maple Tree Documentation](https://docs.kernel.org/core-api/maple_tree.html)
* [virtme-ng Documentation](https://github.com/arighi/virtme-ng)

### Documentation

    man 2 mmap
    man 2 munmap
    man 2 mprotect
    man 2 fork
    man 2 exec
    man 5 proc

### Books

* _Understanding the Linux Kernel, Third Edition by Daniel P. Bovet and Marco Cesati_
* _Linux Kernel Development, Third Edition by Robert Love_
