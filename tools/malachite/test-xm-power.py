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


src = pathlib.Path(sys.argv[1]).with_name("step_jeita_charge.c").read_text()
test = r"""
#include <assert.h>
#include <stdbool.h>
#include <stdio.h>
#include <errno.h>
#include <string.h>
typedef unsigned int u32;
#define SWD_5110MAH 2
#define NVT_5110MAH 3
#define chr_err(...)
#define is_between(a,b,v) ((a) <= (v) && (v) <= (b))
struct device_node { int unused; };
struct platform_device { struct { struct device_node *of_node; } dev; };
struct step_jeita_cfg0 { int low_threshold, high_threshold, value; };
struct mtk_charger {
    struct platform_device *pdev;
    struct step_jeita_cfg0 step_chg_cfg[4];
    int batt_id, iterm_ffc, iterm_ffc_little_warm, iterm_ffc_warm, iterm_ffc_hot;
    int step_fallback_hyst, step_forward_hyst, step_chg_index[2], vbat_now, step_chg_fcc;
};
static char expected[64];
static int cells, reads, selected, pack;
static int of_property_count_elems_of_size(struct device_node *np, char *name, int width) {
    assert(width == 4 && !strcmp(name, expected));
    return cells;
}
static int of_property_read_u32_array(struct device_node *np, char *name, u32 *out, int count) {
    assert(count == 12 && !strcmp(name, expected));
    for (int i=0; i<4; ++i) {
        out[i*3] = 10*i;
        out[i*3+1] = 10*i+9;
        out[i*3+2] = 4-i;
    }
    return 0;
}
static int of_property_read_u32(struct device_node *np, char *name, u32 *out) {
    const char *bands[] = {"", "_little_warm", "_warm", "_hot"};
    char field[64];
    assert(reads < 4);
    snprintf(field, sizeof(field), "iterm_ffc%s_%d_cycle_%d", bands[reads], selected, pack);
    assert(!strcmp(name, field));
    *out = ++reads;
    return 0;
}
""" + "\n" + next(l for l in src.splitlines() if l.startswith("#define XM_STEP_COUNT ")) + "\n"
test += extract("static void get_index(") + extract("static void handle_step_charge(")
test += extract("static int parse_battery_cycle_dts(") + r"""
int main(void) {
    struct platform_device pdev = {0};
    struct mtk_charger m = {.pdev = &pdev};
    for (pack=0; pack<4; ++pack) {
        m.batt_id = pack;
        for (int n=0; n<13; ++n) {
            selected = n ? n*100 : 1;
            snprintf(expected, sizeof(expected), "step_chg_cfg_%d_cycle%s",
                     selected, pack >= 2 ? "_gl" : "");
            reads = 0;
            for (cells=0; cells<=18; ++cells)
                if (cells != 12)
                    assert(parse_battery_cycle_dts(&m, selected) == -EINVAL);
            cells = 12;
            assert(!parse_battery_cycle_dts(&m, selected) && reads == 4);
            assert(m.iterm_ffc == 1 && m.iterm_ffc_little_warm == 2 &&
                   m.iterm_ffc_warm == 3 && m.iterm_ffc_hot == 4);
            for (m.vbat_now=0; m.vbat_now<=40; ++m.vbat_now) {
                handle_step_charge(&m);
                assert(m.step_chg_index[0] < 4 && m.step_chg_fcc == 4-m.vbat_now/10);
            }
        }
    }
    struct step_jeita_cfg0 temp[6] = {{0,1,0},{2,3,0},{4,5,0},{6,7,0},{8,9,0},{10,11,0}};
    int idx[2] = {0};
    get_index(temp, 6, 0, 0, 11, idx, true);
    assert(idx[0] == 5);
}
"""
with tempfile.TemporaryDirectory() as tmp:
    exe = pathlib.Path(tmp) / "steps"
    subprocess.run(["cc", "-std=c11", "-Wall", "-Werror", "-x", "c", "-", "-o", exe],
                   input=test, text=True, check=True)
    subprocess.run([exe], check=True)
print("Verified 52 simulated pack/cycle selections, four charge rows and six temperature rows")

src = pathlib.Path(sys.argv[1]).read_text()
test = r"""
#include <stdbool.h>
#include <assert.h>
#include <errno.h>
#define pdm_err(...)
enum { PDM_SM_EXIT=1, PD_PM_STATE_EXIT=2 };
struct usbpd_pm { void *master_dev; int sm_status, state; };
static int error, reports, dumps;
static int charger_dev_cp_set_en_fail_status(void *dev, bool failed) {
    assert(failed);
    reports++;
    return error;
}
static void charger_dev_cp_dump_register(void *dev) { dumps++; }
static void pdm_move_sm(struct usbpd_pm *p, int state) { p->state = state; }
""" + extract("static void pdm_enable_failed(") + r"""
#define READ_ONCE(x) (x)
#define IS_ERR_OR_NULL(x) (!(x))
enum { MTK_PD_CONNECT_PE_READY_SNK=1, MTK_PD_CONNECT_PE_READY_SNK_PD30=2,
       MTK_PD_CONNECT_PE_READY_SNK_APDO=3, PD_TYPE=4 };
struct mtk_charger { int pd_type; int *pd_adapter; };
static int adapter_dev_get_property(int *p, int key) { assert(key==PD_TYPE); return *p; }
"""
src = pathlib.Path(sys.argv[1]).with_name("mtk_basic_charger.c").read_text()
test += extract("static bool xm_sdp_pd_ready(") + r"""
int main(void) {
    int errors[] = {0,-EOPNOTSUPP,-EIO};
    for (int i=0; i<3; i++) {
        struct usbpd_pm p = {0};
        error = errors[i];
        pdm_enable_failed(&p);
        assert(p.sm_status == PDM_SM_EXIT && p.state == PD_PM_STATE_EXIT);
        assert(reports == i+1 && dumps == i+1);
    }
    for (int state=0; state<=4; ++state) {
        struct mtk_charger c = {.pd_type=state};
        assert(!xm_sdp_pd_ready(&c));
        for (int remote=-1; remote<=4; ++remote) {
            c.pd_adapter = &remote;
            assert(xm_sdp_pd_ready(&c) == (state>0 && state<4 && state==remote));
        }
    }
}
"""
with tempfile.TemporaryDirectory() as tmp:
    exe = pathlib.Path(tmp) / "pd-state"
    subprocess.run(["cc", "-std=c11", "-Wall", "-Werror", "-x", "c", "-", "-o", exe],
                   input=test, text=True, check=True)
    subprocess.run([exe], check=True)
print("Verified 35 SDP state combinations and 3 unconditional pump exits")
