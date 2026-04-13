/* SPDX-License-Identifier: GPL-2.0 */

#ifndef _VMA_HASH_H
#define _VMA_HASH_H

#include <linux/mm_types.h>
#include <linux/slab.h>
#include <linux/hash.h>
#include <linux/list.h>

#define VMA_HASH_BITS 10
#define VMA_HASH_SIZE (1 << VMA_HASH_BITS)
#define VMA_HASH_SHIFT (PAGE_SHIFT + 4)

struct vma_hash_entry {
	unsigned long key; /* vm_start >> VMA_HASH_SHIFT */
	struct vm_area_struct *vma;
	struct hlist_node node;
};

static inline struct vma_hash_entry *vma_hash_entry_alloc(unsigned long key,
							  struct vm_area_struct *vma)
{
	struct vma_hash_entry *entry;

	entry = kmalloc(sizeof(*entry), GFP_KERNEL);
	if (!entry)
		return NULL;
	entry->key = key;
	entry->vma = vma;
	INIT_HLIST_NODE(&entry->node);
	return entry;
}

/*
 * The hash table is a secondary index for find_vma(). If insertion ever
 * fails, the implementation is allowed to destroy the entire table and fall
 * back to the authoritative VMA linked list / rb-tree for correctness.
 */
int vma_hash_table_init(struct mm_struct *mm);
void vma_hash_table_destroy(struct mm_struct *mm);

int vma_hash_insert_vma(struct mm_struct *mm, struct vm_area_struct *vma);
void vma_hash_remove_vma(struct mm_struct *mm, struct vm_area_struct *vma);
struct vm_area_struct *vma_hash_find(struct mm_struct *mm, unsigned long addr);

#endif /* _VMA_HASH_H */
