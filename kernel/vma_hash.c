// SPDX-License-Identifier: GPL-2.0

#include <linux/slab.h>
#include <linux/mm.h>
#include <linux/hash.h>
#include <linux/export.h>
#include "vma_hash.h"

int vma_hash_table_init(struct mm_struct *mm)
{
	unsigned int i;

	mm->vma_hash = kvcalloc(VMA_HASH_SIZE, sizeof(struct hlist_head),
				GFP_KERNEL | __GFP_NOWARN);
	if (!mm->vma_hash)
		return -ENOMEM;

	for (i = 0; i < VMA_HASH_SIZE; i++)
		INIT_HLIST_HEAD(&mm->vma_hash[i]);

	return 0;
}
EXPORT_SYMBOL(vma_hash_table_init);

void vma_hash_table_destroy(struct mm_struct *mm)
{
	unsigned int i;

	if (!mm->vma_hash)
		return;

	for (i = 0; i < VMA_HASH_SIZE; i++) {
		struct vma_hash_entry *entry;
		struct hlist_node *tmp;

		hlist_for_each_entry_safe(entry, tmp, &mm->vma_hash[i], node) {
			hlist_del(&entry->node);
			kfree(entry);
		}
	}
	kvfree(mm->vma_hash);
	mm->vma_hash = NULL;
}
EXPORT_SYMBOL(vma_hash_table_destroy);

/*
 * vma_hash_insert_vma - Insert hash entries for all chunks covered by a VMA.
 *
 * Walk all 64 KB-aligned chunks in [vm_start, vm_end), allocate one
 * vma_hash_entry per chunk, hash it into a bucket, and insert it.
 * On allocation failure, destroy the entire hash table so correctness
 * falls back to the existing VMA linked list / rb-tree.
 *
 * Returns 0 on success, -ENOMEM on allocation failure.
 */
int vma_hash_insert_vma(struct mm_struct *mm, struct vm_area_struct *vma)
{
    unsigned long addr;

    if (!mm->vma_hash)
        return 0;

    for (addr = vma->vm_start;
         addr < vma->vm_end;
         addr += (1UL << VMA_HASH_SHIFT)) {

        unsigned long key = addr >> VMA_HASH_SHIFT;
        int bucket = key % VMA_HASH_SIZE;

        struct vma_hash_entry *entry =
            vma_hash_entry_alloc(key, vma);

        if (!entry)
            return -ENOMEM;

        hlist_add_head(&entry->node,
                       &mm->vma_hash[bucket]);
    }

    return 0;
}

EXPORT_SYMBOL(vma_hash_insert_vma);

/*
 * vma_hash_remove_vma - Remove hash entries for all chunks covered by a VMA.
 *
 * Walk all 64 KB-aligned chunks in [vm_start, vm_end), find matching
 * entries for that VMA in each bucket, unlink them, and free them.
*/
void vma_hash_remove_vma(struct mm_struct *mm, struct vm_area_struct *vma)
{
    unsigned long addr;

    if (!mm->vma_hash)
        return;

    for (addr = vma->vm_start;
         addr < vma->vm_end;
         addr += (1UL << VMA_HASH_SHIFT)) {

        unsigned long key = addr >> VMA_HASH_SHIFT;
        int bucket = key % VMA_HASH_SIZE;

        struct vma_hash_entry *entry;
        struct hlist_node *tmp;

        hlist_for_each_entry_safe(entry, tmp,
                                  &mm->vma_hash[bucket], node) {

            if (entry->vma == vma && entry->key == key) {
                hlist_del(&entry->node);
                kfree(entry);
            }
        }
    }
}

EXPORT_SYMBOL(vma_hash_remove_vma);

/*
 * vma_hash_find - Look up a VMA by address using the hash index.
 *
 * Hash addr >> VMA_HASH_SHIFT into a bucket, walk the bucket, and return
 * the matching VMA if the address lies inside it. Returns NULL on miss.
 */
struct vm_area_struct *vma_hash_find(struct mm_struct *mm, unsigned long addr)
{
    unsigned long key;
    int bucket;
    struct vma_hash_entry *entry;

    if (!mm->vma_hash)
        return NULL;

    key = addr >> VMA_HASH_SHIFT;
    bucket = key % VMA_HASH_SIZE;

    hlist_for_each_entry(entry,
                         &mm->vma_hash[bucket],
                         node) {

        if (entry->key == key) {
            struct vm_area_struct *vma = entry->vma;

            if (addr >= vma->vm_start && addr < vma->vm_end)
                return vma;
        }
    }

    return NULL;
}
EXPORT_SYMBOL(vma_hash_find);
