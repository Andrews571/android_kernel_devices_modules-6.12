#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Run on transformed Xiaomi sources after sched-probe.py and adapt-game.py."""
from pathlib import Path
import os, subprocess, sys, tempfile
root = Path(sys.argv[1]).resolve()
base = Path(__file__).resolve().parent
c=(root/'mi_schedule/mi_schedule.c').read_text()
p=(root/'mi_schedule/mal-proc.inc').read_text()
test="""#include <assert.h>
#include <string.h>
#include <stdlib.h>
#include <stdint.h>
#include <errno.h>
#include <stdio.h>
#include <stdbool.h>
#include <sys/types.h>
#include <limits.h>
struct proc_dir_entry { int id; };
struct file {void *private_data;};
struct seq_file {void *private;};
#define __user
#define __init
#define UID_LIMIT 100000
#define WRITE_ONCE(a,b) ((a)=(b))
#define copy_from_user(d,s,n) (!(s) ? 1 : (memcpy(d,s,n),0))
static int kstrtoint(char *s,int b,int *p){
 char *q;long v=strtol(s,&q,b);
 if (q==s||(*q && strcmp(q,"\\n"))) return -EINVAL;
 if (v>INT_MAX||v<INT_MIN) return -ERANGE;
 *p=v;return 0;
}
static int traced_window,develop_mode,pause_mode,seq,fail_at,live,dirs,syncs,enabled,work;
static struct proc_dir_entry entries[16];
static int reg(int id){assert(live==id-1);if(++seq==fail_at)return -EIO;live++;return 0;}
static void unreg(int id){assert(!dirs && live==id);live--;}
static struct proc_dir_entry *node(void){
 assert(live==4);if(++seq==fail_at)return NULL;
 return &entries[dirs++];
}
#define proc_create(n,m,p,o) (assert(m==0600 && p),node())
#define proc_mkdir(n,p) node()
#define proc_remove(p) do{assert((p)==entries);dirs=0;}while(0)
#define nr_cpu_ids 8
#define STOCK_NR_CPUS 32
#define init_clusters()
#define INIT_WORK(a,b)
#define get_jiffies_64() 1
#define jiffies 1
static unsigned long sys_update_time, package_runtime_times[6];
#define tracepoint_synchronize_unregister() do{assert(!live);syncs++;}while(0)
#define smp_store_release(p,b) do{assert(live==4&&dirs==15);enabled=b;}while(0)
#define schedule_work(p) do{assert(enabled);work++;}while(0)
"""
for i,name in enumerate(['android_vh_free_task','android_vh_dup_task_struct','sched_stat_runtime','android_vh_scheduler_tick'],1):
 test+=f'#define register_trace_{name}(a,b) reg({i})\n#define unregister_trace_{name}(a,b) unreg({i})\n'
test+=p[p.index("static ssize_t trace_package_write"):p.index("#define MI_OPEN")]
test+=p[p.index("static struct proc_dir_entry *package_rootdir"):]
test+=c[c.index('static int __init mi_sched_init'):c.index('module_init(')]
test+="""
int main(void){
 for(fail_at=1;fail_at<=19;fail_at++){
  seq=syncs=0;
  assert(mi_sched_init()<0);
  assert(seq==fail_at && !live && !dirs && !enabled && !work && syncs==(fail_at!=1));
 }
 seq=0;assert(mi_sched_init()==0 && live==4 && dirs==15 && enabled && work==1);
 int uid=0;struct seq_file q={&uid};struct file f={&q};
 assert(trace_package_write(&f,"99999",5,NULL)==5 && uid==99999);
 assert(trace_package_write(&f,"100000",6,NULL)==-ERANGE && uid==99999);
 assert(trace_package_write(&f,"-1",2,NULL)==-ERANGE && uid==99999);
 assert(trace_package_write(&f,"9\\0x",3,NULL)==-EINVAL && uid==99999);
 assert(trace_package_write(&f,NULL,32,NULL)==-E2BIG);
 assert(trace_package_write(&f,NULL,1,NULL)==-EFAULT);
 assert(trace_package_write(&f,"9999999999999",13,NULL)==-ERANGE);
 assert(traced_window_write(&f,"3",1,NULL)==1 && traced_window==3);
 assert(traced_window_write(&f,"4",1,NULL)==-ERANGE && traced_window==3);
 assert(develop_mode_set(&f,"2",1,NULL)==-ERANGE);
 assert(pause_mode_set(&f,"1\\n",2,NULL)==2 && pause_mode==1);
 assert(pause_mode_set(&f,"",0,NULL)==0 && pause_mode==1);
 puts("init: 19 failures, 1 success; proc: 12 cases OK");
}
"""
worker = (root/'migt/worker.c').read_text()
start = worker.index('static bool worker_classify_user(')
end = worker.index('\n}', start) + 2
with tempfile.TemporaryDirectory() as tmp:
    d = Path(tmp)
    (d/'classify.inc').write_text(worker[start:end]+'\n')
    (d/'test-init.c').write_text(test)
    for file in [d/'test-init.c', base/'test-worker-host.c']:
        exe = d/file.stem
        subprocess.run([os.getenv('HOSTCC','cc'),'-I',tmp,'-no-pie','-fsanitize=address,undefined','-fno-sanitize-recover=all',file,'-o',exe],check=True)
        subprocess.run([exe],check=True)
