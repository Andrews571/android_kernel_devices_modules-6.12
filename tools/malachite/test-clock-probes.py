#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Compile MT6878 probe fragments with failure injection, without MMIO."""
import pathlib
import subprocess
import tempfile


def function(path, start):
    src = pathlib.Path(path).read_text()
    i = src.index(start)
    return src[i:src.index("\n}", i)+2] + "\n"


dcm = "drivers/misc/mediatek/dcm/mt6878_dcm_internal.c"
meter = "drivers/clk/mediatek/clk-fmeter-mt6878.c"
test = r"""
#include <stdint.h>
#include <assert.h>
#include <errno.h>
#include <stddef.h>
#define __iomem
#define ARRAY_SIZE(a) (sizeof(a)/sizeof(a[0]))
#define DCM_NODE "dcm"
#define dcm_pr_info(...)
#define pr_err(...)
#define ERR_PTR(e) ((void *)(intptr_t)(e))
#define PTR_ERR(p) ((intptr_t)(p))
#define IS_ERR(p) ((uintptr_t)(p) >= (uintptr_t)-4095)
enum { FM_SYS_NUM = 5 };
static struct device_node { int dummy; } node;
struct platform_device { int dummy; };
static int refs, maps, fail_at, missing, requested, published;
static int tokens[5];
static unsigned long slots[5];
static struct { unsigned long *base; } dcm_base_array[5];
static void *fm_base[5];
static const char *comp_list[5] = {"a","b","c","d","e"};
static int fm_ops;
static void fmeter_set_ops(int *ops) { assert(ops==&fm_ops); published++; }
static struct device_node *of_find_compatible_node(void *a, void *b, const char *c) {
    if (missing == requested) return NULL;
    refs++;
    return &node;
}
static void of_node_put(struct device_node *p) { assert(p == &node && refs); refs--; }
static void *of_iomap(struct device_node *p, unsigned i) {
    assert(p==&node && refs==1 && i<5);
    if (requested++ == fail_at) return NULL;
    return &tokens[maps++];
}
static void iounmap(void *p) {
    assert(maps>0);
    maps--;
    assert(p==&tokens[maps]);
}
"""
test += function(dcm, "int mt_dcm_dts_map(void)")
test += function(meter, "static void __iomem *get_base_from_comp(")
test += function(meter, "static int clk_fmeter_mt6878_probe(")
test += r"""
int main(void) {
    for (int i=0;i<5;i++) dcm_base_array[i].base=&slots[i];
    for (int meter=0;meter<2;meter++) {
        for (int failure=0;failure<=(meter?10:6);failure++) {
            requested=published=maps=0;
            fail_at=failure<5?failure:-1;
            missing=failure>=5?failure-5:-1;
            int success = failure==(meter?10:6);
            int rc=meter?clk_fmeter_mt6878_probe(NULL):mt_dcm_dts_map();
            assert((rc==0)==success && !refs && maps==5*success);
            assert(published==(meter && success));
            for (int i=0;i<5;i++)
                assert((meter?fm_base[i]:(void *)slots[i])==(success?&tokens[i]:NULL));
        }
    }
}
"""
with tempfile.TemporaryDirectory() as tmp:
    binary = pathlib.Path(tmp) / "probe"
    subprocess.run(["cc", "-std=c11", "-Wall", "-Werror", "-x", "c", "-", "-o", binary],
                   check=True, input=test, text=True)
    subprocess.run([binary], check=True)
print("Verified MT6878 clock and DCM probes with 16 failures and two successful initializations")
