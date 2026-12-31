#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Run actual candidate and frequency guards with simulated 8 CPU topology."""
from pathlib import Path
import subprocess,tempfile
root = Path(__file__).resolve().parent
h = (root/'mal-game.h').read_text()
c = (root/'mal-game.c').read_text()
body = h[h.index('struct mal_game_ops {'):h.rindex('#endif')]
freq = c[c.index('static unsigned int mal_limit_freq'):c.rindex('#endif')]
mock = r"""
#include <stdint.h>
#include <assert.h>
#include <stdbool.h>
#include <stddef.h>
#define nr_cpu_ids 8
#define __rcu
#define READ_ONCE(x) (x)
#define rcu_dereference(x) (x)
#define rcu_read_lock() ((void)0)
#define rcu_read_unlock() ((void)0)
#define min(a,b) ((a)<(b)?(a):(b))
typedef struct cpumask {unsigned bits;} cpumask_t;
struct task_struct {cpumask_t *cpus_ptr;};
struct cpufreq_policy {unsigned cpu,min,max;};
#define cpumask_empty(p) (!(p)->bits)
#define cpumask_clear(p) ((p)->bits=0)
#define cpumask_copy(p,q) (*(p)=*(q))
#define cpumask_subset(p,q) (!((p)->bits & ~(q)->bits))
#define cpumask_test_cpu(i,p) ((1u<<(i))&(p)->bits)
#define cpumask_clear_cpu(i,p) ((p)->bits &= ~(1u<<(i)))
#define cpumask_of(i) (&(cpumask_t){1u<<(i)})
#define cpumask_andnot(p,q,r) ((p)->bits=(q)->bits & ~(r)->bits)
#define for_each_cpu(i,p) for(i=0;i<8;i++) if(cpumask_test_cpu(i,p))
#define cpu_active(i) ((i)!=7)
static unsigned int cpufreq_driver_resolve_freq(struct cpufreq_policy *p, unsigned long v) {
 return ((v+99)/100)*100;
}
"""
test=r"""
static int selected,enable=1;
static unsigned excluded;
static int active(void){return enable;}
static int pick(struct task_struct *p){return selected;}
static bool reserve(cpumask_t *m){m->bits=excluded; return true;}
static bool skip(struct task_struct *p,unsigned cpu){return excluded&(1u<<cpu);}
static bool idle(unsigned cpu){return skip(NULL,cpu);}
static void lowest(cpumask_t *m){m->bits &= ~excluded;}
static struct mal_game_ops ops={active,pick,reserve,skip,skip,idle,lowest};
const struct mal_game_ops *mal_game=&ops;
static unsigned target;
static void choose(void *d,unsigned long u,unsigned long v,unsigned long cap,
 unsigned long *f,struct cpufreq_policy *p,bool *update){*f=target;*update=true;}
static mal_freq_fn mal_freq=choose;
"""
main=r"""
int main(void) {
 cpumask_t allow={0x7e};
 struct task_struct p={&allow};
 unsigned n=0;
 for(unsigned candidates=1;candidates<256;candidates++)for(excluded=0;excluded<256;excluded++){
  for(selected=-1;selected<=8;selected++) {
    cpumask_t m={candidates};
    mal_candidates(&p,&m);
    assert(m.bits && !(m.bits&~candidates));
    if(selected>=0 && selected<8 && (candidates&allow.bits&(1u<<selected)))
      assert(m.bits==(1u<<selected));
    if(selected>=0 && (selected==0||selected>=7))assert(m.bits==candidates);
    n++;
  }
  for(int mode=0;mode<2;mode++){
    cpumask_t m={candidates};
    mal_rt_mask(&p,&m,mode);
    assert(m.bits==((candidates&~excluded)?(candidates&~excluded):candidates));
    n++;
  }
 }
 enable=0;
 cpumask_t m={255};
 mal_candidates(&p,&m);mal_rt_mask(&p,&m,true);assert(m.bits==255);
 assert(!mal_skip(&p,0) && !mal_skip(NULL,0));
 struct cpufreq_policy pol={1,500,2200};
 for(target=0;target<3000;target++) {
  unsigned r=mal_limit_freq(&pol,1750,1,1);
  assert(r>=500 && r<=1750);
  if(target<500 || target>=1750)assert(r==1750);
 }
 mal_freq=NULL;
 assert(mal_limit_freq(&pol,1400,1,1)==1400);
 assert(n==783360);
}
"""
with tempfile.TemporaryDirectory() as tmp:
    path=Path(tmp)/'test'
    subprocess.run(['cc','-Wall','-Werror','-std=gnu11','-fsanitize=undefined',
                    '-fno-sanitize-recover=all','-x','c','-','-o',path],
                   text=True,input=mock+body+test+freq+main,check=True)
    subprocess.run([path],check=True)
print('783360 candidate masks, 3000 frequency requests and disabled paths passed')
