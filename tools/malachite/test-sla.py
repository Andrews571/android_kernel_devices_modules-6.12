#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Exercise the real record writer and VMA validation using a host C compiler."""
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess

s = Path(__file__).with_name('sla.c').read_text()
def section(begin, end):
    return s[s.index(begin):s.index(end, s.index(begin))]
code = r"""
#include <stdint.h>
#include <assert.h>
#include <stddef.h>
#include <errno.h>
#include <stdbool.h>
typedef uint64_t u64;
typedef uint32_t u32;
typedef uint16_t u16;
typedef uint8_t u8;
#define READ_ONCE(x) (x)
#define WRITE_ONCE(x,y) ((x)=(y))
#define smp_store_release(p,v) (*(p)=(v))
#define ETH_HLEN 14
#define VM_WRITE 1
#define VM_EXEC 2
#define VM_MAYWRITE 4
#define VM_MAYEXEC 8
#define VM_DONTEXPAND 16
#define VM_DONTDUMP 32
#define vm_flags_set(v,b) ((v)->vm_flags|=(b))
#define vm_flags_clear(v,b) ((v)->vm_flags&=~(b))
#define pde_data(i) (i)
#define file_inode(f) ((f)->tracker)
struct file {struct tracker *tracker;};
struct vm_area_struct {unsigned long vm_start, vm_end, vm_pgoff, vm_flags;};
static int remap_vmalloc_range(struct vm_area_struct *v, void *buf, unsigned long off) {
 assert(buf && !off && v->vm_flags==48);return 0;
}
static u16 limit_ms=5,max_size=4096;
static int test_and_clear_bit(u16 i, u8 *p){int b=p[i];p[i]=0;return b;}
#define __set_bit(i,p) ((p)[i]=1)
struct tracker {struct ring *buf; u64 bytes; u8 pending[65536];};
"""
code += section('#define SLOTS', 'struct tracker {')
code += section('static void record_packet', 'static u64 now_ms')
code += section('static int map_ring', 'static ssize_t read_ring')
code += r"""
int main(void){
 struct ring r={.count=SLOTS};
 struct tracker t={.buf=&r};
 struct file f={&t};
 for(int pages=0;pages<10;pages++)for(int off=0;off<3;off++)for(int flags=0;flags<4;flags++){
    struct vm_area_struct v={0,pages*4096,off,flags|12};
    assert(map_ring(&f,&v)==((pages==5&&!off&&!flags)?0:-EINVAL));
 }
 for(unsigned i=0;i<65536;i++){
    record_packet(&t,i,true,100,i);
    assert(r.index==(2*i+1)%SLOTS && t.pending[i]);
    unsigned index=r.index;
    record_packet(&t,i,false,100,i);
    assert(r.index==(2*i+2)%SLOTS && !t.pending[i] && r.records[index].request);
 }
 assert(t.bytes==13107200);
 r.index=SLOTS-1;
 record_packet(&t,123,false,42,100);
 record_packet(&t,123,false,42,105);
 assert(!r.index && r.records[SLOTS-1].length==112);
 record_packet(&t,123,false,42,106);
 assert(r.index==1);
 record_packet(&t,123,false,4096,106);
 assert(r.index==2);
 r.index=SLOTS;
 u64 before=t.bytes;
 record_packet(&t,1,true,11,1);
 assert(t.bytes==before);
}
"""
with TemporaryDirectory() as d:
    exe = Path(d)/'test'
    subprocess.run(['cc','-std=gnu11','-Wall','-Werror','-fsanitize=undefined',
                    '-fno-sanitize-recover=all','-x','c','-','-o',exe],input=code,text=True,check=True)
    subprocess.run([exe],check=True)
print('SLA record layout, 120 VMA cases, 65536 port pairs, wrap and merge passed')
