COM 274, Linux Kernel Internals: Data Structures for Open Computing
===================================================================
# Project #3: Death by a Thousand Pages

## General Information

In this project, you will add a redundant per-process hash index for `find_vma()` to the Linux 5.15 kernel, hidden behind a `CONFIG_VMA_HASH_LOOKUP` configuration option. When enabled, every VMA contributes one hash entry per 64 KB chunk of address space it covers. Lookups become hash-based, but every VMA insertion, removal, split, merge, and fork must now maintain both the existing red-black tree and the new hash index. You will benchmark both kernels under workloads that stress VMA management, then compare the results against a stock Linux 6.8 kernel that uses a Maple Tree instead of a red-black tree.

## Steps

### Part 1: Setup

1. Connect to the course server using SSH.

        ssh auca

2. Clone your project repository from GitHub if you have not done so already.

        git clone <your-repository-url>
        cd project-3-*

    When Git asks for your username, enter your GitHub username or the email address associated with your GitHub account. When it asks for your password, do not enter your GitHub password. Instead, use a personal access token (classic) generated from your GitHub account settings. See [this guide](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/managing-your-personal-access-tokens) for instructions on how to create one.

3. Set your name and e-mail address in Git if you have not done so.

        git config --global user.name "First Last Name"
        git config --global user.email "email@example.com"

    You can set any name and email you like, but we strongly recommend using your university email address and your first and last name so that your commits are easy to identify.

4. Create a fresh copy of the kernel source tree. This project uses Linux 5.15, not the 6.8 kernel from earlier projects. The clean kernel sources are located at `/usr/local/src/linux-5.15.0-176`. If you have a `~/linux-5.15.0-176` directory from a previous attempt, remove it first.

        rm -rf ~/linux-5.15.0-176
        cp -r /usr/local/src/linux-5.15.0-176 ~/linux-5.15.0-176
        cd ~/linux-5.15.0-176

5. Initialize a Git repository inside your kernel copy so you can track your changes and generate patches later.

        git init
        git add -A
        git commit -m "Initial commit"

### Part 2: Study the Existing Code

Before writing any code, examine how the kernel currently manages virtual memory areas. The `mm` subsystem is large, but you only need to understand a handful of functions. This section maps out the ones that matter.

6. Open `include/linux/mm_types.h` and find `struct mm_struct`. This structure describes a process's entire virtual address space. Key fields to notice:

        vim include/linux/mm_types.h

    * `mmap`: head of the sorted linked list of VMAs.
    * `mm_rb`: root of the red-black tree that indexes the VMAs by address.
    * `vmacache_seqnum`: sequence number for the per-thread VMA cache.

    Use the Elixir cross-reference at <https://elixir.bootlin.com/linux/v5.15/source/include/linux/mm_types.h> to navigate more easily.

7. Open `mm/mmap.c` and find the `find_vma()` function. This is the core lookup: given an address, find the first VMA whose `vm_end` is greater than that address.

        vim mm/mmap.c

    Notice how it first checks the per-thread `vmacache`, then walks the red-black tree (`mm->mm_rb`) using `rb_entry` to compare addresses. The tree provides _O(log n)_ lookup. We will replace this path with a hash lookup when the config option is enabled, falling back to a linked-list walk for addresses that fall in gaps between VMAs.

8. In the same file, find the `__vma_link_rb()` function. This inserts a new VMA into the red-black tree and updates the gap tracking. Every `mmap` call that creates a new VMA goes through this function.

    We will add a hash insert call here so that new VMAs are also indexed in the hash table.

9. Find the `__vma_unlink()` function. This removes a VMA from both the linked list and the red-black tree. It is called when a VMA is being deleted (e.g., during `munmap`).

    We will add a hash remove call here.

10. Find the `__vma_adjust()` function. This is the most complex modification point. It handles VMA boundary changes during `mprotect()` (which splits or merges VMAs), partial `munmap()`, and `mremap()`. When a VMA's `vm_start` or `vm_end` changes, or when an adjacent VMA is adjusted, the hash entries for the old boundaries must be removed and new entries inserted.

    We will add hash remove-before and insert-after calls around the boundary changes.

11. Find the `detach_vmas_to_be_unmapped()` function. This detaches a range of VMAs from the tree during `munmap`. Each detached VMA must also be removed from the hash.

12. Find the `exit_mmap()` function. This tears down a process's entire address space on exit. The hash table must be destroyed here, even if the mm has no VMAs (which can happen if `dup_mmap()` failed during fork).

13. Open `kernel/fork.c` and find the `mm_init()` function. This initializes a new `mm_struct`. We will allocate the hash table here and clean it up on failure paths.

    Also notice `dup_mmap()` in the same file: when a process forks, `dup_mmap()` copies each VMA and calls `__vma_link_rb()` to insert it into the child's tree. Because `__vma_link_rb()` already has our hash insert hook, the child's hash table is populated automatically during fork. No separate fork hook is needed.

14. Understand why the hash index degrades performance. The red-black tree stores one node per VMA. The hash index stores one entry per 64 KB chunk of address space. A 4 KB VMA needs 1 hash entry, which is similar. But a 10 MB VMA needs about 160 hash entries. A `fork()` that copies 100 MB of mappings must allocate and insert over 1500 hash entries in the child. A `munmap()` of a large mapping must find and remove all its entries. The asymmetry is the sabotage: lookup is _O(1)_, but maintenance is _O(mapped size)_ instead of _O(number of VMAs)_.

### Part 3: Copy the VMA Hash Header

15. The header file is provided in your repository at `kernel/vma_hash.h`. It contains the `struct vma_hash_entry` definition, hash constants, an inline allocation helper, and function declarations. Copy it into the kernel source tree:

        cp ~/project-3-*/kernel/vma_hash.h ~/linux-5.15.0-176/mm/vma_hash.h

    Open the file and study its contents:

        vim ~/linux-5.15.0-176/mm/vma_hash.h

    The inline helper `vma_hash_entry_alloc()` is already implemented. It allocates a new entry with `kmalloc(GFP_KERNEL)`, initializes its fields, and returns the pointer (or `NULL` on failure). We use `GFP_KERNEL` because these allocations happen under the `mmap_lock` semaphore, where sleeping is allowed.

    The hash constants are:
    * `VMA_HASH_BITS = 10`: the hash table has 1024 buckets.
    * `VMA_HASH_SIZE = 1024`: number of buckets.
    * `VMA_HASH_SHIFT = PAGE_SHIFT + 4`: each chunk covers 16 pages (64 KB).

### Part 4: Complete the VMA Hash Implementation

16. The source file is provided in your repository at `kernel/vma_hash.c`. It contains five functions: two already implemented and three that you need to complete. Copy it into the kernel source tree:

        cp ~/project-3-*/kernel/vma_hash.c ~/linux-5.15.0-176/mm/vma_hash.c

    Open the file and fill in the three function bodies marked with `TODO` comments:

        vim ~/linux-5.15.0-176/mm/vma_hash.c

    The following two functions are already implemented for you. Study them to understand the patterns used by the rest of the API:

    * `vma_hash_table_init(mm)`: allocates the hash bucket array using `kvcalloc()` and initializes each bucket with `INIT_HLIST_HEAD()`. Returns 0 on success, `-ENOMEM` on failure.

    * `vma_hash_table_destroy(mm)`: walks every bucket, frees every entry, then frees the bucket array with `kvfree()`. Sets `mm->vma_hash` to `NULL`.

    You need to implement the following three functions:

    * `vma_hash_insert_vma(mm, vma)`: compute the chunk range `[vm_start >> VMA_HASH_SHIFT, (vm_end - 1) >> VMA_HASH_SHIFT]`. For each chunk key in that range, allocate a `vma_hash_entry` with `vma_hash_entry_alloc()`, hash the key with `hash_long(key, VMA_HASH_BITS)` to get the bucket index, and insert the entry at the head of that bucket with `hlist_add_head()`. If any allocation fails, call `vma_hash_table_destroy(mm)` to drop the entire index (graceful degradation) and return `-ENOMEM`. If `mm->vma_hash` is `NULL`, return 0 immediately (the table was already destroyed).

    * `vma_hash_remove_vma(mm, vma)`: compute the same chunk range. For each chunk key, find the bucket, walk it with `hlist_for_each_entry_safe()`, and remove the entry whose `key` and `vma` pointer both match. Use `hlist_del()` and `kfree()`. If `mm->vma_hash` is `NULL`, return immediately.

    * `vma_hash_find(mm, addr)`: compute `key = addr >> VMA_HASH_SHIFT`, hash it to a bucket, walk the bucket with `hlist_for_each_entry()`, and return the first entry whose `key` matches and whose VMA's `[vm_start, vm_end)` range contains `addr`. Return `NULL` on miss. If `mm->vma_hash` is `NULL`, return `NULL`.

### Part 5: Add the Kernel Configuration Option

17. Open `init/Kconfig` and add a new configuration entry at the end of the file.

        vim ~/linux-5.15.0-176/init/Kconfig

    Add the following block at the end:

        config VMA_HASH_LOOKUP
        	bool "Use VMA chunk hash index for lookup (EXPERIMENTAL)"
        	default n
        	help
        	  This option adds a redundant 64 KB chunk hash index for
        	  find_vma() while keeping the red-black tree as the authoritative
        	  structure. Lookup becomes hash-based, but mmap/munmap/fork and
        	  VMA adjustment paths must maintain one hash entry per chunk.

        	  WARNING: Enabling this will degrade mmap/munmap/fork performance
        	  and increase per-process memory usage.

        	  If unsure, say N.

    Be careful with indentation. Kconfig uses a single tab for the option keyword and a tab followed by two spaces for the help text body.

### Part 6: Modify Existing Kernel Files

18. Open `include/linux/mm_types.h`. In `struct mm_struct`, add a hash table pointer. Insert these lines after the `mm_rb` field:

        vim ~/linux-5.15.0-176/include/linux/mm_types.h

    Add:

        #ifdef CONFIG_VMA_HASH_LOOKUP
        		struct hlist_head *vma_hash;
        #endif

19. Open `kernel/fork.c`. Add a conditional include for the hash header near the other includes:

        vim ~/linux-5.15.0-176/kernel/fork.c

    Add after `#include <linux/mm.h>`:

        #ifdef CONFIG_VMA_HASH_LOOKUP
        #include "../mm/vma_hash.h"
        #endif

    In the `mm_init()` function, after the line `mm->mm_rb = RB_ROOT;`, add:

        #ifdef CONFIG_VMA_HASH_LOOKUP
        	mm->vma_hash = NULL;
        #endif

    Further down in `mm_init()`, after the `mm_alloc_pgd(mm)` call and before `init_new_context()`, add the hash table allocation:

        #ifdef CONFIG_VMA_HASH_LOOKUP
        	if (vma_hash_table_init(mm))
        		goto fail_nopgd;
        #endif

    In the `fail_nocontext:` error path, add cleanup before `mm_free_pgd(mm)`:

        #ifdef CONFIG_VMA_HASH_LOOKUP
        	vma_hash_table_destroy(mm);
        #endif

20. Open `mm/mmap.c`. Add a conditional include near the top:

        vim ~/linux-5.15.0-176/mm/mmap.c

    Add after `#include <linux/vmacache.h>`:

        #ifdef CONFIG_VMA_HASH_LOOKUP
        #include "vma_hash.h"
        #endif

    In `__vma_link_rb()`, after the `vma_rb_insert(vma, &mm->mm_rb);` line, add:

        #ifdef CONFIG_VMA_HASH_LOOKUP
        	vma_hash_insert_vma(mm, vma);
        #endif

    In `__vma_unlink()`, after `vmacache_invalidate(mm);`, add:

        #ifdef CONFIG_VMA_HASH_LOOKUP
        	vma_hash_remove_vma(mm, vma);
        #endif

    In `__vma_adjust()`, after the `vma_interval_tree_remove(next, root)` block and before the `if (start != vma->vm_start)` block, add:

        #ifdef CONFIG_VMA_HASH_LOOKUP
        	if (start != vma->vm_start || end != vma->vm_end)
        		vma_hash_remove_vma(mm, vma);
        	if (adjust_next)
        		vma_hash_remove_vma(mm, next);
        #endif

    After the boundary updates (after the `next->vm_pgoff` adjustment) and before the `if (file)` block, add:

        #ifdef CONFIG_VMA_HASH_LOOKUP
        	if (start_changed || end_changed)
        		vma_hash_insert_vma(mm, vma);
        	if (adjust_next)
        		vma_hash_insert_vma(mm, next);
        #endif

    In `find_vma()`, replace the function body with a conditional. Add at the start of the function body, after the opening brace:

        #ifdef CONFIG_VMA_HASH_LOOKUP
        	struct vm_area_struct *vma;

        	mmap_assert_locked(mm);

        	vma = vma_hash_find(mm, addr);
        	if (vma)
        		return vma;

        	/* Gap address: walk the linked list */
        	for (vma = mm->mmap; vma; vma = vma->vm_next)
        		if (vma->vm_end > addr)
        			return vma;
        	return NULL;
        #else

    And add `#endif` just before the closing `}` of the function, after the last `return vma;`. This wraps the entire original function body in the `#else` branch.

    In `detach_vmas_to_be_unmapped()`, inside the `do { ... } while` loop, after `vma_rb_erase(vma, &mm->mm_rb);`, add:

        #ifdef CONFIG_VMA_HASH_LOOKUP
        		vma_hash_remove_vma(mm, vma);
        #endif

    In `exit_mmap()`, find the early return `if (!vma) return;` and change it to a goto:

        if (!vma)	/* Can happen if dup_mmap() received an OOM */
        	goto destroy_hash;

    At the end of `exit_mmap()`, after `vm_unacct_memory(nr_accounted);`, add:

        destroy_hash:
        #ifdef CONFIG_VMA_HASH_LOOKUP
        	vma_hash_table_destroy(mm);
        #endif

21. Open `mm/Makefile`. Add the build rule for `vma_hash.c` when the configuration option is enabled.

        vim ~/linux-5.15.0-176/mm/Makefile

    Add the following line at the end:

        obj-$(CONFIG_VMA_HASH_LOOKUP) += vma_hash.o

### Part 7: Build and Test the Stock Kernel

22. Create a second copy of the kernel source tree for the sabotaged kernel. Having separate trees for each configuration avoids rebuilding when switching between them.

        cp -r ~/linux-5.15.0-176 ~/linux-5.15.0-176-sabotaged

    Build the stock kernel using `virtme-ng`. Since `CONFIG_VMA_HASH_LOOKUP` defaults to `n`, the stock kernel is built automatically. You will see a number of warnings. That is OK as long as it is not an error.

        cd ~/linux-5.15.0-176
        vng --build

    The `ccache` utility is configured on the server to speed up repeated compilations if you build at the root of your home directory `~/`.

23. Boot the stock kernel and verify that it works. The `--memory` flag gives the virtual machine enough RAM.

        vng --memory 4G -- uname -r

    You should see the kernel version string printed. The kernel should boot and shut down cleanly.

### Part 8: Build and Test the Sabotaged Kernel

24. Build the sabotaged kernel in the second tree. The `--kconfig` command generates a `.config` from scratch, and `--configitem` overrides a specific configuration option. Then `--build` compiles the kernel.

        cd ~/linux-5.15.0-176-sabotaged
        vng --kconfig --configitem CONFIG_VMA_HASH_LOOKUP=y
        vng --build

25. Boot the sabotaged kernel and verify that it works.

        vng --memory 4G -- uname -r

26. Verify that your VMA hash functions are compiled into the kernel by checking the symbol table.

        vng --memory 4G -- grep vma_hash /proc/kallsyms

    You should see lines showing `vma_hash_table_init`, `vma_hash_table_destroy`, `vma_hash_insert_vma`, `vma_hash_remove_vma`, and `vma_hash_find` symbols.

### Part 9: Run the Grader Sanity Check

27. Run the grader sanity check to verify your implementation handles VMA operations correctly. This exercises mmap, page touches, mprotect (split/merge), partial munmap, MAP_FIXED remap, and fork with copy-on-write verification.

    On the stock kernel:

        cd ~/linux-5.15.0-176
        vng --memory 4G -- bash ~/project-3-*/\.github/scripts/vm_grader.sh

    On the sabotaged kernel:

        cd ~/linux-5.15.0-176-sabotaged
        vng --memory 4G -- bash ~/project-3-*/\.github/scripts/vm_grader.sh

    Both should print `GRADER_SANITY_PASS`. If the sabotaged kernel fails, your hash insert/remove logic has a bug. Common issues: wrong chunk range calculation, forgetting to handle the `mm->vma_hash == NULL` case, or not removing entries before boundary changes in `__vma_adjust`.

### Part 10: Generate the Patch

28. Go to your kernel source directory and generate a patch containing all your changes. Stage all files first so the patch includes both modified files and new files:

        cd ~/linux-5.15.0-176
        git add -A
        git diff --cached > ~/project-3-*/kernel/changes.patch

    This captures all modifications to `mm_types.h`, `fork.c`, `mmap.c`, `Kconfig`, `mm/Makefile`, and the new files `mm/vma_hash.h` and `mm/vma_hash.c`.

    Verify the patch looks correct:

        cat ~/project-3-*/kernel/changes.patch

    It should show unified diff hunks for each modified and new file.

### Part 11: Compile the Benchmark Tools

29. Compile the benchmarks on the host:

        cd ~/project-3-*/benchmark
        make

### Part 12: Explore Kernel Memory

Before running the automated benchmarks, explore the kernel's slab allocator to see the memory cost of the hash index directly. The Linux slab allocator manages pools of same-sized kernel objects (called caches). Each cache tracks how many objects are active. The tools in this section let you observe those caches in real time, the same way `perf` in Project 1 let you observe CPU overhead.

30. Boot the sabotaged kernel interactively. Running `vng` without a `--` command drops you into a root shell inside the VM:

        cd ~/linux-5.15.0-176-sabotaged
        vng --memory 4G

31. Inside the VM, run `slabtop` in one-shot mode, sorted by number of active objects:

        sudo slabtop -o -s a | head -20

    Find the `kmalloc-32` and `vm_area_struct` lines. `kmalloc-32` is the general-purpose 32-byte slab cache where the hash entries (`struct vma_hash_entry`) are allocated. Note the `ACTIVE` count for `kmalloc-32`. This is your baseline.

32. Still inside the VM, read `/proc/slabinfo` directly to see the raw data that `slabtop` summarizes:

        sudo head -2 /proc/slabinfo

    The first line is a version header. The second is the column legend: `name`, `<active_objs>`, `<num_objs>`, `<objsize>`, and so on. The `active_objs` column is the count of currently allocated objects in that cache.

        sudo grep -E '^(kmalloc-32|vm_area_struct) ' /proc/slabinfo

    Record these two numbers.

33. Now create 200 large anonymous mappings and observe the slab caches change. Run this sequence (ensure to remove indentation from the code when pasting):

        python3 -c "
        import mmap, time
        regions = [mmap.mmap(-1, 10*1024*1024) for _ in range(200)]
        time.sleep(15)
        " &
        sleep 2
        echo '=== After creating 200 x 10 MB mappings ==='
        sudo grep -E '^(kmalloc-32|vm_area_struct) ' /proc/slabinfo
        wait

    The `kmalloc-32` active object count should jump by roughly 30,000. Each 10 MB VMA covers about 160 chunks (10 MB / 64 KB), so 200 VMAs produce about 200 × 160 = 32,000 hash entries. This is the memory cost of the sabotage, visible in real time.

34. Run the two supporting tools to see the same data from different angles:

        sudo vmstat -m | head -5
        sudo vmstat -m | grep -E 'kmalloc-32|vm_area_struct'

    `vmstat -m` shows the same caches in a simpler table format.

        grep -E '^(Slab|SReclaimable|SUnreclaim):' /proc/meminfo

    `/proc/meminfo` shows aggregate slab totals. These are too coarse for per-cache analysis but useful as a sanity check.

35. Exit the sabotaged VM:

        exit

    Now boot the stock kernel interactively and repeat the same experiment:

        cd ~/linux-5.15.0-176
        vng --memory 4G

    Inside the stock VM (remove indent first when pasting):

        sudo grep -E '^(kmalloc-32|vm_area_struct) ' /proc/slabinfo
        python3 -c "
        import mmap, time
        regions = [mmap.mmap(-1, 10*1024*1024) for _ in range(200)]
        time.sleep(15)
        " &
        sleep 2
        sudo grep -E '^(kmalloc-32|vm_area_struct) ' /proc/slabinfo
        wait

    On the stock kernel, `kmalloc-32` should show zero or near-zero growth. The `vm_area_struct` count grows by about 200, the same as on the sabotaged kernel, because both kernels allocate one VMA per mapping. The difference is entirely in the hash entries, which only the sabotaged kernel maintains.

36. Exit the stock VM:

        exit

    You have now seen the sabotage's memory cost with your own eyes. `slabtop` and `/proc/slabinfo` are the right tools for this kind of kernel memory analysis: they show per-cache object counts, letting you pinpoint exactly which data structure is responsible for the growth. The automated `memory_probe.sh` in the benchmark suite captures this same data programmatically for your results.

### Part 13: Run the 5.15 Benchmarks

The benchmark suite includes a synthetic VMA benchmark (measuring mmap, munmap, and fork latency), a quick fork+exec benchmark, and a metadata memory probe that measures slab allocator usage. The timing benchmarks use a single-vCPU VM pinned to one physical core for consistent results. The memory probe runs in a separate VM without CPU pinning, because the slab allocator needs multiple CPUs to report accurate object counts.

37. Run the timing benchmarks on the stock kernel. Benchmark output goes to stdout and is captured on the host with a redirect. `$XDG_RUNTIME_DIR` is a per-user temporary directory that avoids collisions with other students on the shared server.

        cd ~/linux-5.15.0-176
        taskset -c 0 vng --cpus 1 --memory 4G -- bash ~/project-3-*/benchmark/run_benchmark.sh stock > "$XDG_RUNTIME_DIR/stock.txt"

38. Run the memory probe on the stock kernel in a separate VM. The output goes to a separate file, then is appended using `cat`.

        vng --memory 4G -- bash ~/project-3-*/benchmark/memory_probe.sh 200 10 12 > "$XDG_RUNTIME_DIR/stock_mem.txt"
        cat "$XDG_RUNTIME_DIR/stock_mem.txt" >> "$XDG_RUNTIME_DIR/stock.txt"

39. Run both on the sabotaged kernel.

        cd ~/linux-5.15.0-176-sabotaged
        taskset -c 0 vng --cpus 1 --memory 4G -- bash ~/project-3-*/benchmark/run_benchmark.sh sabotaged > "$XDG_RUNTIME_DIR/sabotaged.txt"
        vng --memory 4G -- bash ~/project-3-*/benchmark/memory_probe.sh 200 10 12 > "$XDG_RUNTIME_DIR/sabotaged_mem.txt"
        cat "$XDG_RUNTIME_DIR/sabotaged_mem.txt" >> "$XDG_RUNTIME_DIR/sabotaged.txt"

### Part 14: Set Up the 6.8 Maple Tree Kernel

Project 3 requires a three-way comparison. The third kernel is a stock Linux 6.8, which replaced the VMA red-black tree with a Maple Tree. You do not modify this kernel; you only build it and run the same user-space benchmarks.

40. Create a fresh copy of the 6.8 kernel and build it.

        rm -rf ~/linux-6.8.0-106-maple
        cp -r /usr/local/src/linux-6.8.0-106 ~/linux-6.8.0-106-maple
        cd ~/linux-6.8.0-106-maple
        vng --build

41. Boot the 6.8 kernel to verify it works.

        vng --memory 4G -- uname -r

### Part 15: Run the 6.8 Maple Tree Benchmarks

42. Run the same benchmarks on the 6.8 kernel.

        cd ~/linux-6.8.0-106-maple
        taskset -c 0 vng --cpus 1 --memory 4G -- bash ~/project-3-*/benchmark/run_benchmark.sh maple > "$XDG_RUNTIME_DIR/maple.txt"
        vng --memory 4G -- bash ~/project-3-*/benchmark/memory_probe.sh 200 10 12 > "$XDG_RUNTIME_DIR/maple_mem.txt"
        cat "$XDG_RUNTIME_DIR/maple_mem.txt" >> "$XDG_RUNTIME_DIR/maple.txt"

    Important: the memory probe samples `/proc/slabinfo`, which reflects the running kernel's slab allocator. On the 6.8 kernel, you may not see a `maple_node` slab cache in `/proc/slabinfo`. This is expected and does not indicate a problem.

### Part 16: Generate Results and Write Your Analysis

43. Use the provided analysis script to generate the summary CSVs and comparison plot.

        cd ~/project-3-*
        python3 benchmark/plot_results.py "$XDG_RUNTIME_DIR/stock.txt" "$XDG_RUNTIME_DIR/sabotaged.txt" results/ "$XDG_RUNTIME_DIR/maple.txt"

    This produces:

    * `results/synthetic_results.csv`: a comparison table of synthetic benchmark times for all three kernels.
    * `results/fork_exec_comparison.csv`: fork+exec timing for all three kernels.
    * `results/memory_probe_summary.csv`: slab memory deltas for all three kernels.
    * `results/performance.png`: a performance comparison chart for all three kernels.
    * `results/memory.png`: a slab memory usage comparison chart for all three kernels.

44. Examine the results. The sabotaged kernel should show clearly higher times for mmap, munmap, and fork operations, especially for large mappings. The fork+exec loop should show a dramatic slowdown. The memory probe should show a large `kmalloc-32` delta on the sabotaged kernel (each hash entry is a small slab object). The Maple Tree kernel should behave similarly to the 5.15 stock kernel, not exhibiting the pathological overhead of the hash sabotage.

45. Create a file `results/Analysis.md` explaining your benchmark results. Cover:

    * Timing benchmarks: For each of the synthetic operations and the fork+exec loop, describe what the numbers show for all three kernels. Explain _why_ the sabotaged kernel is slower in terms of data-structure maintenance cost. Why are large mappings hit harder than small ones?

    * Memory observations: Describe what you observed when you ran `slabtop` and `/proc/slabinfo` interactively on the sabotaged kernel versus the stock kernel in Part 12. How many `kmalloc-32` objects appeared when you created 200 large mappings? Why does the stock kernel not show this growth? Connect the observation to the hash index: how many entries does a 10 MB VMA generate, and how does that multiply across 200 mappings?

    * Maple Tree comparison: Explain why the 6.8 Maple Tree performs similarly to the 5.15 RB-tree despite being a different data structure. Why is "slightly slower on one microbenchmark" not the same as "bad design"?

    * Conclusion: Which benchmark or tool best captures the real failure mode, and why?

    There is no required length. A clear, concise explanation (a few paragraphs) is better than a long one that repeats the questions back.

### Part 17: Submit

46. Copy your completed files back into your project repository:

        cp ~/linux-5.15.0-176/mm/vma_hash.h ~/project-3-*/kernel/vma_hash.h
        cp ~/linux-5.15.0-176/mm/vma_hash.c ~/project-3-*/kernel/vma_hash.c

47. Verify your repository structure:

        project-3-*/
        ├── ...
        ├── kernel/
        │   ├── vma_hash.h
        │   ├── vma_hash.c
        │   └── changes.patch
        └── results/
            ├── synthetic_results.csv
            ├── performance.png
            ├── fork_exec_comparison.csv
            ├── memory_probe_summary.csv
            ├── memory.png
            └── Analysis.md

48. Commit and push your changes.

        cd ~/project-3-*
        git add kernel/vma_hash.h kernel/vma_hash.c kernel/changes.patch
        git add results/
        git commit -m "Finish Project 3: Death by a Thousand Pages"
        git push

49. Go to the GitHub Actions page for your repository and verify that the automated grader passes all checks. If any gate fails, read the error output, fix the issue, and push again.

50. Submit the URL of your successful commit on GitHub to our course [LMS](https://ecourse.auca.kg/course/view.php?id=7222).

## Deadlines

Refer to the course LMS (e-Courses) for information about the deadline.
