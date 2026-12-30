#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
# Exercise the real record builder with synthetic files. This does not test
# kernel locking, access control, delayed-work timing or process scheduling.
set -euo pipefail
cd "$(dirname "$0")"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cat > "$work/test.c" <<'C'
#define _GNU_SOURCE
#include <assert.h>
#include <errno.h>
#include <limits.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/stat.h>
typedef uint8_t u8;
typedef uint64_t u64;
typedef int64_t s64;
typedef uint32_t u32;
typedef int32_t s32;
typedef unsigned long pgoff_t;
typedef int vm_fault_t;
struct timespec64 { s64 tv_sec, tv_nsec; };
struct inode { int i_mode; u64 i_ino; loff_t size; struct timespec64 stamp; };
struct file { struct inode inode; char *f_path; unsigned refs; };
struct work_struct { int value; };
struct list_head { struct list_head *next, *prev; };
#define LIST_HEAD(x) struct list_head x = { &x, &x }
#define list_first_entry(h,t,n) ((t *)(h)->next)
#define list_for_each_entry(r,h,n) for ((r)=(void *)(h)->next; (void *)(r)!=(void *)(h); (r)=(void *)(r)->n.next)
static void list_add_tail(struct list_head *n, struct list_head *h)
{ n->prev=h->prev; n->next=h; h->prev->next=n; h->prev=n; }
static void list_del(struct list_head *n)
{ n->prev->next=n->next; n->next->prev=n->prev; }
static void bitmap_set(unsigned long *bits, unsigned int start, unsigned int n)
{ for (unsigned i=start;i<start+n;i++) bits[i/64]|=1UL<<(i%64); }
static struct { int pid,tgid; } task={11,11}, *current=&task;
static unsigned test_uid=10054;
static bool admin=true;
static unsigned long jiffies;
#define HZ 100
#define PAGE_SIZE 4096
#define PAGE_SHIFT 12
#define VM_FAULT_ERROR 1
#define U32_MAX UINT32_MAX
#define S64_MAX INT64_MAX
#define __user
#define __kuid_val(x) (x)
#define current_uid() test_uid
#define file_inode(f) (&(f)->inode)
#define get_file(f) ((f)->refs++, (f))
#define fput(f) assert((f)->refs-- > 0)
#define inode_get_mtime(i) (i)->stamp
#define i_size_read(i) (i)->size
#define READ_ONCE(x) (x)
#define WRITE_ONCE(x,y) ((x)=(y))
#define DEFINE_MUTEX(x) int x
#define DEFINE_SPINLOCK(x) int x
#define spin_lock_irqsave(l,f) ((f)=0)
#define spin_unlock_irqrestore(l,f) ((void)(f))
#define spin_lock_irq(l)
#define spin_unlock_irq(l)
#define mutex_lock(l)
#define mutex_unlock(l)
#define ARRAY_SIZE(x) (sizeof(x)/sizeof(*(x)))
#define DIV_ROUND_UP_ULL(x,y) (((x)+(y)-1)/(y))
#define BITS_TO_LONGS(x) (((x)+63)/64)
#define struct_size(p,n,w) (sizeof(*(p))+(w)*sizeof(*(p)->n))
#define min_t(t,x,y) ((t)(x)<(t)(y)?(t)(x):(t)(y))
#define IS_ERR(p) (!(p))
#define d_path(p,b,n) (*(p))
#define strscpy(p,s,n) snprintf(p,n,"%s",s)
#define kvcalloc(n,s,g) calloc(n,s)
#define kcalloc kvcalloc
#define kvzalloc(n,g) calloc(1,n)
#define kzalloc kvzalloc
#define kvmalloc(n,g) malloc(n)
#define kvfree free
#define kfree free
#define cond_resched()
#define time_after_eq(x,y) ((x)>=(y))
#define DECLARE_DELAYED_WORK(a,b) int a
#define mod_delayed_work(a,b,c)
#define capable(c) admin
#define copy_from_user(d,s,n) (memcpy(d,s,n),0)
#define copy_to_user copy_from_user
#define get_user(d,p) ((d)=*(p),0)
C
sed -n '/^#define LB_NAME/,/^static const struct file_operations/{ /^static const struct file_operations/!p; }' board-compat/lb.c >> "$work/test.c"
cat >> "$work/test.c" <<'C'
#define send(n,p) lb_ioctl(NULL,CMD(n),(unsigned long)(p))
int main(void)
{
	struct file f={{S_IFREG,37,70*PAGE_SIZE,{3,7}},"/data/app/base.apk",0};
	struct size_request q={{10054,11,"pkg"},0};
	struct names names={};
	admin=false;
	assert(send(1,&q)==-EPERM);
	admin=true;
	assert(send(1,&q)==0 && send(1,&q)==-EBUSY);
	struct app debug={10054,22,""};
	assert(!send(2,&debug) && active.pid == 11);
	test_uid++;
	on_read(NULL,&f,0,1);
	test_uid--;
	on_read(NULL,&f,-1,2);
	on_read(NULL,&f,S64_MAX,2);
	on_map(NULL,&f,0,3,4,VM_FAULT_ERROR);
	assert(!used);
	on_read(NULL,&f,4095,2);
	on_map(NULL,&f,0,63,65,0);
	on_map(NULL,&f,0,69,100,0);
	assert(used==3 && f.refs==3 && debug_samples==3);
	assert(send(5,&q)==0 && f.refs==0);
	assert(send(7,&q)==0 && q.size==272+280+296+16);
	struct info *result=calloc(1,q.size);
	result->id=q.id;
	result->size=280;
	assert(send(8,result)==-EINVAL);
	result->size=q.size;
	assert(!send(8,result) && result->files==1);
	struct entry *e=(void *)result->data;
	assert(e->words==2 && e->pages==70 && e->ino==37);
	assert(e->bits[0]==((1UL<<63)|3) && e->bits[1]==35);
	assert(!send(9,&names) && names.count==1 && !strcmp(names.ids[0].name,"pkg"));
	free(result);
	assert(!send(3,&q) && !count && !bytes && send(7,&q)==-ENOENT);
	assert(!send(1,&q));
	for (unsigned i=0;i<MAX_EVENTS+5;i++) capture(&f,0,0);
	assert(used==MAX_EVENTS && !send(6,&q) && !f.refs);
	assert(!send(1,&q));
	capture(&f,1,2);
	jiffies=deadline;
	expire(NULL);
	assert(!f.refs && !events && !count);
	memset(q.id.name,'x',256);
	assert(send(1,&q)==-EINVAL);
	puts("Verified LB request sizes, identity filters, ranges, bitmaps, abort and expiry");
}
C
gcc -std=gnu11 -O1 -g -no-pie -fsanitize=address,undefined -fno-sanitize-recover=all "$work/test.c" -o "$work/test"
"$work/test"
