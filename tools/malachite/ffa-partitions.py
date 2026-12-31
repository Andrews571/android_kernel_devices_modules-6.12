# SPDX-License-Identifier: GPL-2.0-only
"""Exercise the FF-A RX path with synthetic 1.0 and 1.1 partition descriptors."""
from pathlib import Path
import subprocess
import tempfile

root = Path("drivers/misc/mediatek/trusted_mem/ffa_v11")
driver = (root/"driver.c").read_text()
hdr = (root/"arm_ffa.h").read_text()
def extract(text, marker):
    start = text.index(marker)
    return text[start:text.index("\n}", start)+2]

code = r"""
#include <assert.h>
#include <stdint.h>
#include <string.h>
typedef uint32_t u32;
typedef uint16_t u16;
typedef struct { unsigned long a0,a1,a2,a3,a4,a5; } ffa_value_t;
#define FFA_VERSION_1_0 0x10000
#define FFA_ERROR 0x84000060
#define FFA_PARTITION_INFO_GET 0x84000068
#define PARTITION_INFO_GET_RETURN_COUNT_ONLY 1
static unsigned char rx[4096];
static struct { int rx_lock; u32 version; void *rx_buffer; } state = { .rx_buffer = rx };
static typeof(state) *drv_info = &state;
static int releases, failed, count_only;
static unsigned stride;
static void mutex_lock(int *v) { assert(!*v); *v = 1; }
static void mutex_unlock(int *v) { assert(*v); *v = 0; }
static void ffa_rx_release(void) { assert(state.rx_lock); releases++; }
static int ffa_to_linux_errno(int code) { assert(code == -2); return -22; }
static void invoke_ffa_fn(ffa_value_t req, ffa_value_t *res) {
    assert(state.rx_lock && req.a0 == FFA_PARTITION_INFO_GET);
    assert(req.a1 == 1 && req.a2 == 2 && req.a3 == 3 && req.a4 == 4);
    assert(req.a5 == (unsigned)count_only);
    res->a0 = failed ? FFA_ERROR : 0x84000061;
    res->a2 = failed ? -2 : 2;
    res->a3 = state.version == FFA_VERSION_1_0 || count_only ? 0 : stride;
}
""" + extract(hdr,"struct ffa_partition_info {") + ";\n" + extract(driver,"static int\n__ffa_partition_info_get(") + r"""
#define query(b,n) __ffa_partition_info_get(1,2,3,4,b,n)
int main(void) {
    _Static_assert(sizeof(struct ffa_partition_info)==24, "descriptor layout");
    unsigned sizes[] = {8,24,32};
    for (int i=0;i<3;i++) {
        struct ffa_partition_info out[2] = {0};
        stride = sizes[i];
        state.version = FFA_VERSION_1_0 + !!i;
        releases = failed = 0;
        count_only = !!i;
        for (unsigned j=0;j<2;j++) {
            struct ffa_partition_info entry = {.id=11+j,.exec_ctxt=1,.properties=257,.uuid={10+j}};
            memcpy(rx+j*stride,&entry,i ? sizeof(entry) : 8);
        }
        assert(query(NULL,0)==2 && releases==!i && !state.rx_lock);
        count_only = 0;
        assert(query(out,2)==2 && releases==1+!i && !state.rx_lock);
        for (unsigned j=0;j<2;j++) {
            assert(out[j].id==11+j && out[j].exec_ctxt==1 && out[j].properties==257);
            assert(out[j].uuid[0]==(i ? 10+j : 0));
        }
        failed = 1;
        assert(query(out,2)==-22 && !state.rx_lock && releases==1+!i);
    }
}
"""
with tempfile.TemporaryDirectory() as tmp:
    exe = Path(tmp)/"ffa-rx"
    subprocess.run(["cc","-Wall","-Werror","-std=gnu11","-fsanitize=undefined",
                    "-fno-sanitize-recover=all","-x","c","-","-o",exe],
                   input=code, text=True, check=True)
    subprocess.run([exe],check=True)
print("FF-A RX passed: count, copy and error for 8, 24 and 32 byte strides")

# FF-A 1.0 discovery supplies no UUID. Exercise the actual notifier and fallback.
binding = r"""
#include <stdint.h>
#include <assert.h>
#include <stdlib.h>
#include <stdbool.h>
typedef uint32_t u32;
typedef uint16_t u16;
typedef struct { unsigned value; } uuid_t;
struct notifier_block;
struct ffa_device_id { uuid_t uuid; };
struct ffa_driver { const struct ffa_device_id *id_table; };
struct device { struct ffa_driver *driver; };
struct ffa_device { struct device dev; u16 vm_id; uuid_t uuid; };
#define BUS_NOTIFY_BIND_DRIVER 1
#define NOTIFY_OK 1
#define NOTIFY_DONE 0
#define to_ffa_dev(d) ((struct ffa_device *)(d))
#define to_ffa_driver(d) (d)
#define uuid_is_null(p) (!(p)->value)
#define uuid_copy(d,s) (*(d)=*(s))
static int calls, reply, releases;
static void kfree(void *ptr) { releases++; free(ptr); }
""" + extract(hdr,"struct ffa_partition_info {") + r""";
static int ffa_partition_probe(const uuid_t *uuid,struct ffa_partition_info **out) {
    calls++;
    assert(uuid->value==7);
    if (reply>0) {
        *out=calloc(2,sizeof(**out));
        assert(*out);
        (*out)[0].id=11;
        (*out)[1].id=12;
    }
    return reply;
}
""" + extract(driver,"void ffa_device_match_uuid(") + "\n" + extract(driver,"static int\nffa_bus_notifier(") + r"""
static void check(int event,int id,int initial,int count,int expected,int probes) {
    struct ffa_device_id table={.uuid={7}};
    struct ffa_driver drv={.id_table=&table};
    struct ffa_device d={.dev={&drv},.vm_id=id,.uuid={initial}};
    reply=count; calls=releases=0;
    assert(ffa_bus_notifier(NULL,event,&d.dev)==(event==BUS_NOTIFY_BIND_DRIVER));
    assert(calls==probes && releases==(probes && reply>0) && d.uuid.value==expected);
}
int main(void) {
    check(1,12,0,2,7,1);
    check(1,13,0,2,0,1);
    check(1,12,9,2,9,0);
    check(1,12,0,0,0,1);
    check(1,12,0,-22,0,1);
    check(0,12,0,2,0,0);
}
"""
with tempfile.TemporaryDirectory() as tmp:
    exe = Path(tmp)/"ffa-bind"
    subprocess.run(["cc","-Wall","-Werror","-std=gnu11","-fsanitize=undefined",
                    "-fno-sanitize-recover=all","-x","c","-","-o",exe],
                   input=binding,text=True,check=True)
    subprocess.run([exe],check=True)
print("FF-A UUID matching passed six simulated binding scenarios")
