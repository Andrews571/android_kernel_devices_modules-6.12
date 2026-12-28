#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Run the actual vendor bus selectors and MiTEE shared-memory setup on a host."""
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import uuid

bus = Path("drivers/misc/mediatek/trusted_mem/ffa_v11")
src = Path(sys.argv[1]).read_text()
target = uuid.UUID("06bb3aea-7b38-4dad-a70f-f59986572611")
table = src.split("mitee_ffa_device_id[] = {", 1)[1].split("};", 1)[0]
fields = [int(x, 16) for x in re.findall(r"0x[0-9a-fA-F]+", table)]
raw = b"".join(n.to_bytes(size, "big") for n, size in zip(fields, [4,2,2]+[1]*8, strict=True))
if raw != target.bytes or ".id_table = mitee_ffa_device_id," not in src:
    raise ValueError("MiTEE partition binding changed")


def function(code, name):
    start = code.index(name)
    return code[start:code.index("\n}", start)+2] + "\n"


code = r"""
#include <assert.h>
#include <errno.h>
#include <stdint.h>
#include <limits.h>
#include <string.h>
#include <stdlib.h>
typedef struct { unsigned char b[16]; } uuid_t;
static const uuid_t empty;
#define uuid_equal(a,b) (!memcmp((a),(b),16))
#define uuid_is_null(a) uuid_equal(a,&empty)
#define uuid_copy(a,b) memcpy(a,b,16)
#define kfree free
struct device_driver { int dummy; };
struct device { struct device_driver *driver; };
struct ffa_device { struct device dev; uuid_t uuid; int vm_id; };
struct ffa_device_id { uuid_t uuid; };
struct ffa_driver {
    struct device_driver driver;
    const struct ffa_device_id *id_table;
    int (*probe)(struct ffa_device *);
};
#define to_ffa_dev(p) ((struct ffa_device *)(p))
#define to_ffa_driver(p) ((struct ffa_driver *)(p))
struct ffa_partition_info { int id; };
struct notifier_block { int dummy; };
enum { BUS_NOTIFY_BIND_DRIVER=1, NOTIFY_OK=1, NOTIFY_DONE=0 };
static int replies, probes;
static int ffa_partition_probe(const uuid_t *u, struct ffa_partition_info **p) {
    if (replies > 0) {
        *p = calloc(replies, sizeof(**p));
        for (int i=0; i<replies; ++i) (*p)[i].id = 10+i;
    }
    return replies;
}
static int bind_client(struct ffa_device *d) { probes++; return 0; }
"""
for path, symbols in (("bus.c", ["static int ffa_device_match(", "static int ffa_device_probe("]),
                      ("driver.c", ["void ffa_device_match_uuid(", "static int\nffa_bus_notifier("])):
    for symbol in symbols:
        code += function((bus / path).read_text(), symbol)
code += "static const uuid_t target = {{" + ",".join(map(str,raw)) + "}};\n"
code += r"""
static void selection(void) {
    struct ffa_device_id ids[2] = {0};
    ids[0].uuid = target;
    struct ffa_driver driver = {{0}, ids, bind_client};
    struct ffa_device dev = {{&driver.driver}, target, 11};
    for (int n=-1; n<=2; n++) {
        replies=n;
        dev.uuid=empty;
        assert(ffa_device_match(&dev.dev,&driver.driver));
        assert(ffa_bus_notifier(NULL,BUS_NOTIFY_BIND_DRIVER,&dev.dev)==NOTIFY_OK);
        assert(ffa_device_probe(&dev.dev)==(n==2 ? 0 : -ENODEV));
    }
    assert(uuid_equal(&target,&dev.uuid) && probes==1);
    assert(ffa_device_match(&dev.dev,&driver.driver));
    assert(!ffa_device_probe(&dev.dev) && probes==2);
    for (int i=0;i<16;i++) {
        dev.uuid=target;
        dev.uuid.b[i]^=1;
        assert(!ffa_device_match(&dev.dev,&driver.driver));
    }
}
#define OPTEE_FFA_GET_SHM_CONFIG 10
#define OPTEE_SMC_SHM_CACHED 1
#define OPTEE_SHM_NUM_PRIV_PAGES 1
#define PAGE_SIZE 4096UL
#define PAGE_SHIFT 12
#define MEMREMAP_WB 1
#define roundup(x,y) (((x)+(y)-1)&~((y)-1))
#define rounddown(x,y) ((x)&~((y)-1))
#define pr_info(...)
#define pr_err(...)
#define ERR_PTR(n) ((void *)(intptr_t)(n))
#define IS_ERR(x) ((uintptr_t)(x)>=(uintptr_t)-4095)
typedef unsigned long phys_addr_t;
struct ffa_send_direct_data { unsigned long data0,data1,data2; };
struct ffa_msg_ops { int (*sync_send_receive)(struct ffa_device *,struct ffa_send_direct_data *); };
struct ffa_ops { const struct ffa_msg_ops *msg_ops; };
static struct ffa_send_direct_data reply;
static int error, fail, maps, mgrs, calls;
static char buffer[16384];
static int send_reply(struct ffa_device *dev,struct ffa_send_direct_data *d) {
    assert(d->data0==10); *d=reply; return error;
}
static void *memremap(unsigned long addr,size_t size,int flags) {
    assert(addr==4096 && size==8192);
    if (fail==1) return NULL;
    maps++; return buffer;
}
static void memunmap(void *p) { assert(p==buffer); maps--; }
static void *tee_shm_pool_mgr_alloc_res_mem(unsigned long v, phys_addr_t p,size_t s,int shift) {
    calls++;
    assert(s==4096 && p==4096*calls && v==(uintptr_t)buffer+p-4096);
    if (fail==calls+1) return ERR_PTR(-ENOMEM);
    mgrs++; return (void *)v;
}
static void tee_shm_pool_mgr_destroy(void *mgr) { mgrs--; }
static void *tee_shm_pool_alloc(void *a, void *b) { return fail==4 ? ERR_PTR(-ENOMEM) : a; }
""" + function(src, "static struct tee_shm_pool *optee_ffa_shm_memremap(") + r"""
int main(void) {
    selection();
    struct ffa_msg_ops msg={send_reply};
    struct ffa_ops ops={&msg};
    struct ffa_send_direct_data cases[]={
        {1,1,1},{0,4096,1},{4096,8192,0},{ULONG_MAX-2,4,1},
        {ULONG_MAX-2,1,1},{8192,0,1},{1,12287,1}};
    for (int n=0;n<14;n++) {
        void *va=NULL;
        reply=cases[n<6?n:6];
        calls=0; error=n==6?-EIO:n==7?1:0;
        fail=n>=8 && n<12?n-7:0;
        if (n==13) reply=(struct ffa_send_direct_data){4096,8192,1};
        void *pool=optee_ffa_shm_memremap(NULL,&ops,&va);
        if (n<12) {
            assert(IS_ERR(pool) && !va && !maps && !mgrs);
            if (n<8) assert(!calls);
        } else {
            assert(pool==buffer && va==buffer && maps==1 && mgrs==2);
            maps=mgrs=0;
        }
    }
}
"""
with tempfile.TemporaryDirectory() as tmp:
    exe = Path(tmp) / "transport"
    subprocess.run(["cc","-std=c11","-Wall","-Werror","-x","c","-","-o",exe],
                   input=code, text=True, check=True)
    subprocess.run([exe], check=True)
print("Verified MiTEE selection on FF-A 1.0/1.1 fixtures and 14 shared-memory cases")
