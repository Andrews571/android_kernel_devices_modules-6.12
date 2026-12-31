// SPDX-License-Identifier: GPL-2.0-only
/* Standalone fixtures for the transformed worker. No kernel ABI assumptions. */
#include <stdint.h>
#include <stdlib.h>
#include <assert.h>
#include <stdbool.h>
#include <stdio.h>
#include <stddef.h>
typedef uint32_t u32;
typedef int32_t s32;
typedef uint64_t u64;
typedef int64_t s64;
typedef unsigned char u8;
struct list_head {struct list_head *next;};
struct task_struct {int usage;struct mi_task_struct *mi;};
struct migt_task_state {u32 flags,pad,score,pad2;u64 rest[24];};
struct mi_task_struct {struct list_head user_node;struct task_struct *task;u32 uid;u8 pad[396];struct migt_task_state gt;};
_Static_assert(offsetof(struct mi_task_struct,gt)==0x1a0,"layout");
struct user_struct {u32 uid;};
struct mi_user_struct {struct list_head tasks;};
struct row {unsigned long unknown_00,score;} user_array[1024];
static int fail,locked,gets_n,puts_n,mode;
#define kcalloc(n,z,f) (fail?NULL:calloc(n,z))
#define kfree free
#define worker_snapshot_render(x)
#define read_lock_irq(x) assert(locked++==0)
#define read_unlock_irq(x) assert(--locked==0)
#define list_empty(x) ((x)->next==(x))
#define list_entry(n,t,f) ((t *)(n))
#define get_mi_task_struct(x) ((x)->mi)
static bool refcount_inc_not_zero(int *p){if(!*p)return false;gets_n++;(*p)++;return true;}
static void put_task_struct(struct task_struct *p){assert(!locked&&p->usage==2);puts_n++;p->usage--;}
#define __kuid_val(x) (x)
#define worker_reset_runtime() (mode==1)
#define GT_FIELD(g,t,o) (*(t*)((u8*)(g)+(o)))
#define GT_FLAGS(g) ((g)->flags)
#define is_render_thread(t) (mode==2)
#define is_frender_sibling(t) (mode==3)
#define worker_clear_roles(g) ((g)->flags=0)
#define set_render_as_stask 1
#define worker_request_fas(t) assert((t)->usage==2)
#define migt_render_debug (mode==4)
#define printk(...)
#define worker_candidate(i) ((mode==5 && (i)==0)?NULL:((struct migt_task_state *)user_array[i].unknown_00))
#define worker_owner(g) (mode==6?NULL:((struct mi_task_struct *)((u8*)(g)-0x1a0))->task)
#define worker_select_super(n) 0
#define stask_candidate_num 2U
#define vip_task_max_num 15U
#define ip_task_max_num 25U
static int cmp(const void *x,const void *y){unsigned long a=((const struct row*)x)->score,b=((const struct row*)y)->score;return (a<b)-(a>b);}
#define sort(a,c,z,f,u) qsort(a,c,z,f)
#include "classify.inc"
static struct mi_task_struct a[2048];
static struct task_struct t[2048];
int main(){
 int sizes[]={0,1,2,1023,1024,1025,2048},total=0;
 for(int j=0;j<7;j++)for(mode=0;mode<10;mode++)for(fail=0;fail<2;fail++){
  int n=sizes[j];struct mi_user_struct mu;struct user_struct u={1000};
  mu.tasks.next=&mu.tasks;
  for(int k=0;k<n;k++){
   t[k].usage=(mode==7 && k%2)?0:1;
   t[k].mi=mode==8?NULL:&a[k];a[k].task=&t[k];a[k].uid=mode==9?0:1000;a[k].gt.score=k+1;
   a[k].user_node.next=mu.tasks.next;mu.tasks.next=&a[k].user_node;
  }
  gets_n=puts_n=0;
  assert(worker_classify_user(&mu,&u)==(!fail && n>0));
  int expect=fail?0:(mode==7?(n+1)/2:n);
  assert(gets_n==(expect>1024?1024:expect)&&gets_n==puts_n&&!locked);
  for(int k=0;k<1024;k++)assert(!user_array[k].unknown_00&&!user_array[k].score);
  total++;
 }
 printf("MIGT worker: %d cases OK\n",total);
}
