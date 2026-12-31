# SPDX-License-Identifier: GPL-2.0-only
"""Host tests of the actual scheduler decisions and descriptor handling."""
from pathlib import Path
import subprocess
import tempfile

here = Path(__file__).resolve().parent
cpq = (here/"cpq.c").read_text()
mi = (here/"mi_memory.c").read_text()
common = r"""
#include <stdint.h>
#include <stdbool.h>
#include <stddef.h>
#include <errno.h>
#include <assert.h>
#include <string.h>
#include <stdio.h>
typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
typedef uint64_t u64;
"""
memory = common + r"""
#include "mi_format.h"
#define QUERY_DESC_MAX_SIZE 255
#define UPIU_QUERY_OPCODE_READ_DESC 1
#define HEALTH_DESC_PARAM_LIFE_TIME_EST_B 4
#define DEVICE_DESC_PARAM_MANF_ID 24
#define DEVICE_DESC_PARAM_PRDCT_NAME 21
#define DEVICE_DESC_PARAM_PRDCT_REV 42
#define GEOMETRY_DESC_PARAM_DEV_CAP 4
enum desc_idn { QUERY_DESC_IDN_DEVICE=0, QUERY_DESC_IDN_STRING=5,
                QUERY_DESC_IDN_GEOMETRY=7, QUERY_DESC_IDN_HEALTH=9 };
struct ufs_hba { int stage; };
static int error_at, truncate_at;
static u16 get_unaligned_be16(const u8 *p) { return p[0]*256 + p[1]; }
static u64 get_unaligned_be64(const u8 *p) {
    u64 val = 0;
    for (int i=0; i<8; i++) val=(val<<8)|p[i];
    return val;
}
static int ufshcd_query_descriptor_retry(struct ufs_hba *h, int op,
        enum desc_idn kind, u8 index, u8 sel, u8 *d, int *len) {
    assert(op==1 && !sel && *len==255);
    h->stage++;
    if (h->stage==error_at) return -ETIMEDOUT;
    d[1]=kind;
    switch(kind) {
    case QUERY_DESC_IDN_DEVICE:
        d[0]=43; d[21]=2; d[42]=3; d[24]=1; d[25]=0xce; break;
    case QUERY_DESC_IDN_STRING:
        assert(index==2 || index==3);
        d[0]=6; d[3]=index==2?'M':'F'; d[5]=' '; break;
    case QUERY_DESC_IDN_GEOMETRY:
        d[0]=12; d[8]=0x1d; break;
    case QUERY_DESC_IDN_HEALTH:
        d[0]=5; d[2]=1; d[3]=2; d[4]=3; break;
    }
    *len=d[0]-(h->stage==truncate_at);
    return 0;
}
""" + mi[mi.index("struct mi_snapshot {"):mi.index("/* No wait")] + r"""
int main(void) {
    struct mi_snapshot s;
    struct ufs_hba h={0};
    u32 ranks[]={32,32}, bad[]={0,64}, overflow[]={UINT32_MAX};
    assert(mi_ranks(ranks,2)==8 && mi_ranks(ranks,9)==-EINVAL);
    assert(mi_ranks(bad,2)<0 && mi_ranks(overflow,1)<0);
    assert(!strcmp(mi_vendor(6),"SKHYNIX") && !strcmp(mi_vendor(0),"UNKNOWN"));
    assert(mi_capacity(0)<0 && mi_capacity(UINT64_MAX)<0);
    assert(mi_capacity(128ULL<<21)==128 && mi_capacity((128ULL<<21)+1)==256);
    assert(collect(&h,MI_HEALTH,&s)==0 && s.data[4]==3);
    assert(collect(&h,MI_DEVICE,&s)==0 && s.id==0x1ce);
    h.stage=0;
    assert(!collect(&h,MI_SUMMARY,&s) && h.stage==4 && s.gib==256);
    assert(!strcmp(s.model,"M") && !strcmp(s.rev,"F"));
    for(int i=1;i<=4;i++) {
        h.stage=0; error_at=i; truncate_at=0;
        assert(collect(&h,MI_SUMMARY,&s)==-ETIMEDOUT && h.stage==i);
        h.stage=0; error_at=0; truncate_at=i;
        assert(collect(&h,MI_SUMMARY,&s)==-EPROTO && h.stage==i);
    }
    u8 buf[255]={4,5,0,10};
    char dest[128];
    u32 value=0;
    u8 bytes[]={0,0x81,2,3,4};
    assert(!mi_field(bytes,5,1,4,&value) && value==0x81020304U);
    assert(mi_field(bytes,4,1,4,&value)==-ENODATA && value==0x81020304U);
    assert(mi_field(bytes,5,1,3,&value)==-EINVAL);
    assert(mi_field(bytes,5,-1,1,&value)==-EINVAL);
    assert(mi_field(bytes,5,INT32_MAX,1,&value)==-ENODATA);
    assert(!mi_field(bytes,5,3,2,&value) && value==0x304);
    assert(!mi_field(bytes,5,4,1,&value) && value==4);
    assert(!mi_string(buf,4,5,dest,sizeof(dest)) && !strcmp(dest,"?"));
    assert(mi_string(buf,4,5,dest,1)==-EOVERFLOW);
    assert(mi_string(buf,4,7,dest,2)==-EPROTO);
    for(int n=0;n<=255;n++) {
        buf[0]=n;
        for(int len=0;len<=255;len++) {
            int ret=mi_string(buf,len,5,dest,sizeof(dest));
            assert((ret==0)==(n>=4 && n<=len && !(n&1)));
        }
    }
    puts("UFS descriptor length matrix, read errors, DRAM and capacity passed");
}
"""
scheduler = common + r"""
#define READ 0
#define WRITE 1
#define READ_ONCE(x) (x)
#define NSEC_PER_SEC 1000000000ULL
#define HRTIMER_MODE_REL 0
#define pr_err(...) ((void)0)
#define spin_lock_irqsave(p,f) do { assert(!*(p)); ++*(p); (f)=0; } while(0)
#define spin_unlock_irqrestore(p,f) do { assert(*(p)==1 && !(f)); --*(p); } while(0)
#define container_of(p,t,m) ((t *)((char *)(p)-offsetof(t,m)))
typedef int spinlock_t;
struct list_head { bool pending; };
struct request_queue { int runs; };
struct rb_root { int dummy; };
struct hrtimer { int armed; };
struct request { int dir; unsigned int size; };
#define rq_data_dir(r) ((r)->dir)
#define blk_rq_bytes(r) ((r)->size)
#define ns_to_ktime(x) (x)
#define hrtimer_is_queued(t) ((t)->armed)
#define list_empty_careful(l) (!(l)->pending)
enum hrtimer_restart { HRTIMER_NORESTART };
static void hrtimer_start(struct hrtimer *t,u64 n,int mode) {
    assert(n && mode==0); t->armed=1;
}
static int hrtimer_try_to_cancel(struct hrtimer *t) { t->armed=0; return 1; }
static void blk_mq_run_hw_queues(struct request_queue *q,bool async) {
    assert(async); q->runs++;
}
""" + cpq[cpq.index("static const unsigned int ufs_timecost_table"):cpq.index("static u64 cpq_slice_idle")] + cpq[cpq.index("enum cpq_data_dir {"):cpq.index("/* Maps an I/O")] + cpq[cpq.index("static void cpq_update_group_cost"):cpq.index("/*\n * cpq_dispatch_requests selects")] + cpq[cpq.index("static bool cpq_no_work_for_prio"):cpq.index("static struct request *cpq_fb_dispatch_request")] + r"""
int main(void) {
    struct request_queue q={0};
    struct cpq_data d={.queue=&q, .timer_flag=true, .io_threshold=8,
                       .rq_in_driver={8,0}, .cpq_slice_idle=1000000};
    struct cpq_per_group *fg=&d.per_group[0], *bg=&d.per_group[1];
    fg->time_out=4000; bg->time_out=1000;
    bg->per_prio[1].fifo_list[1].pending=true;
    assert(cpq_select_group(&d)==fg && d.wait_request && d.idle_slice_timer.armed);
    cpq_idle_slice_timer(&d.idle_slice_timer);
    assert(!q.runs && d.wait_request);
    d.idle_slice_timer.armed=0;
    cpq_idle_slice_timer(&d.idle_slice_timer);
    assert(q.runs==1 && !d.wait_request);
    assert(cpq_select_group(&d)==bg);
    fg->per_prio[1].dispatch.pending=true;
    assert(cpq_select_group(&d)==fg);
    fg->time_cost=4000;
    assert(cpq_select_group(&d)==bg && !fg->time_cost);
    bg->time_cost=1000;
    assert(cpq_select_group(&d)==fg && !bg->time_cost);
    fg->per_prio[1].dispatch.pending=false; d.timer_flag=true;
    assert(cpq_select_group(&d)==fg && d.wait_request);
    fg->per_prio[1].dispatch.pending=true;
    assert(cpq_select_group(&d)==fg && !d.wait_request && !d.idle_slice_timer.armed);
    cpq_idle_slice_timer(&d.idle_slice_timer);
    assert(q.runs==1);
    fg->per_prio[1].dispatch.pending=false; d.timer_flag=true; d.cpq_slice_idle=0;
    assert(cpq_select_group(&d)==bg && !d.wait_request);
    for (int dir=0;dir<2;dir++) {
        for (int i=0;i<8;i++) {
            struct request rq={dir,4096U<<i};
            fg->time_cost=0;
            cpq_update_group_cost(&rq,fg);
            assert(fg->time_cost==ufs_timecost_table[dir][i]);
            rq.size++;
            fg->time_cost=0;
            cpq_update_group_cost(&rq,fg);
            assert(fg->time_cost==ufs_timecost_table[dir][i<7?i+1:7]);
        }
    }
    puts("CPQ queue restart, cancellation, group transitions and cost boundaries passed");
}
"""
with tempfile.TemporaryDirectory() as tmp:
    for name,source in (("memory",memory),("scheduler",scheduler)):
        binpath=Path(tmp)/name
        subprocess.run(["cc","-I",here,"-std=gnu11","-Wall","-Werror","-O2",
                        "-fsanitize=undefined","-fno-sanitize-recover=all",
                        "-x","c","-","-o",binpath],input=source,text=True,check=True)
        subprocess.run([binpath],check=True)
