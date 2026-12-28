#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Compile the patched PD parser and teardown helpers with host test doubles."""
import pathlib
import subprocess
import sys
import tempfile

src = pathlib.Path(sys.argv[1]).read_text()


def extract(name):
    start = src.index(name)
    return src[start:src.index("\n}", start)+2]


test = r"""
#include <assert.h>
#include <stdbool.h>
#include <errno.h>
#define EPROBE_DEFER 517
#define pdm_err(...)
#define pdm_info(...)
struct device_node { int dummy; };
struct device { struct device_node *of_node; };
struct charger_device { struct device dev; };
""" + extract("struct pdm_dts_config {") + r""";
struct usbpd_pm {
    struct device *dev;
    struct pdm_dts_config dts_config;
    int vbus_control_gpio, nb, psy_change_work, main_sm_work;
    bool support_4_1_mode;
    int *usb_psy, *batt_psy;
    struct charger_device *master_dev, *charger_dev;
};
static int failed, calls, gpio, stage, refs;
static int of_property_read_u32(struct device_node *n, const char *k, int *p)
{
    *p = ++calls;
    return calls == failed ? -EINVAL : 0;
}
#define of_property_read_bool(n,k) false
#define of_get_named_gpio(n,k,i) gpio
static void power_supply_unreg_notifier(int *v) { assert(stage++ == 0); }
static void cancel_work_sync(int *v) { assert(stage++ == 1); }
static void cancel_delayed_work_sync(int *v) { assert(stage++ == 2); }
static void power_supply_put(int *v) { assert(v); refs++; }
static void put_device(struct device *d) { assert(d); refs++; }
""" + extract("static int pd_policy_parse_dt(") + extract("static void pdm_stop_work(") + extract("static void pdm_put_refs(") + r"""
int main(void) {
    struct device_node n = {0};
    struct device dev = {0};
    struct usbpd_pm pm = {.dev = &dev};
    assert(pd_policy_parse_dt(&pm) == -EINVAL);
    dev.of_node = &n;
    for (failed = 1; failed <= 22; failed++) {
        calls = 0;
        assert(pd_policy_parse_dt(&pm) == -EINVAL && calls == failed);
    }
    failed = calls = 0;
    gpio = -ENOENT;
    assert(pd_policy_parse_dt(&pm) == 0 && calls == 22);
    gpio = -EPROBE_DEFER;
    assert(pd_policy_parse_dt(&pm) == -EPROBE_DEFER);
    gpio = 12;
    assert(pd_policy_parse_dt(&pm) == 0 && pm.vbus_control_gpio == 12);
    pdm_stop_work(&pm);
    assert(stage == 3);
    struct charger_device a = {0}, b = {0};
    for (int mask = 0; mask < 16; mask++) {
        refs = 0;
        pm.master_dev = mask & 1 ? &a : 0;
        pm.charger_dev = mask & 2 ? &b : 0;
        pm.usb_psy = mask & 4 ? &calls : 0;
        pm.batt_psy = mask & 8 ? &failed : 0;
        pdm_put_refs(&pm);
        assert(refs == __builtin_popcount(mask));
    }
}
"""
with tempfile.TemporaryDirectory() as tmp:
    exe = pathlib.Path(tmp) / "check"
    subprocess.run(["cc", "-std=c11", "-Wall", "-Werror", "-x", "c", "-", "-o", exe],
                   input=test, text=True, check=True)
    subprocess.run([exe], check=True)
print("PD checks passed: 22 field failures, missing DT, GPIO, work order, 16 ownership cases")
