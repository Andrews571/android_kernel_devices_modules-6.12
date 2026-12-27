#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Exercise the staged Xiaomi battery worker on the host with fake providers."""
from pathlib import Path
import subprocess
import sys
import tempfile

src = Path(sys.argv[1]).read_text()
worker = src[src.index("#define AUTHENTIC_COUNT_MAX"):src.index("static int __init auth_battery_init")]
prelude = r"""
#include <assert.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <errno.h>
#include <string.h>
#define MAX_SUPPLY 3
#define pr_err(...) ((void)0)
#define pr_info(...) ((void)0)
#define HARDWARE_BATTERY_ID 1
#define hardwareinfo_set_prop(a,b) ((void)0)
#define msecs_to_jiffies(x) (x)
#define to_delayed_work(x) (x)
#define container_of(p,t,f) ((t*)((char*)(p)-offsetof(t,f)))
static int auth_index, scheduled;
static const char *auth_device_name[] = {"a","b","c"};
struct work_struct { int unused; };
struct provider { int status, id_error; uint8_t id; };
static struct provider *available[MAX_SUPPLY];
struct auth_data {
    struct provider *auth_dev[MAX_SUPPLY];
    struct work_struct dwork;
    int retry_authentic;
    bool auth_result;
    uint8_t batt_id;
};
static struct provider *get_batt_auth_by_name(const char *s) { return available[*s-'a']; }
static int auth_device_start_auth(struct provider *p) { return p->status; }
static int auth_device_get_batt_id(struct provider *p, uint8_t *id) {
    *id = p->id;
    return p->id_error;
}
static void schedule_delayed_work(struct work_struct *w, int ms) {
    assert(w && ms == 200);
    scheduled++;
}
"""
cases = r"""
int main(void) {
    struct auth_data info = {.batt_id = 255};
    for (int i = 0; i < 3; i++) {
        auth_battery_dwork(&info.dwork);
        assert(!info.auth_result && info.batt_id == 255);
    }
    assert(scheduled == 2);
    struct provider bad = {-EIO, 0, 1}, unknown = {0, 0, 255}, good = {0, 0, 2};
    info = (struct auth_data){.batt_id = 255};
    available[1] = &bad;
    auth_battery_dwork(&info.dwork);
    assert(!info.auth_result);
    available[2] = &good;
    auth_battery_dwork(&info.dwork);
    assert(info.auth_result && auth_index == 2 && info.batt_id == 2);
    info = (struct auth_data){.batt_id = 255};
    available[0] = &unknown;
    available[2] = NULL;
    auth_battery_dwork(&info.dwork);
    assert(!info.auth_result);
    unknown.id = 3;
    unknown.id_error = -EIO;
    available[1] = NULL;
    info.auth_dev[1] = NULL;
    auth_battery_dwork(&info.dwork);
    assert(!info.auth_result && info.batt_id == 255);
    unknown.id_error = 0;
    auth_battery_dwork(&info.dwork);
    assert(info.auth_result && auth_index == 0 && info.batt_id == 3);
}
"""
with tempfile.TemporaryDirectory() as td:
    exe = Path(td) / "check"
    subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror", "-x", "c",
                    "-", "-o", exe], input=prelude + worker + cases, text=True, check=True)
    subprocess.run([exe], timeout=5, check=True)
print("Battery worker: absent, rejected, late, unknown ID, failed ID read and recovery passed")
