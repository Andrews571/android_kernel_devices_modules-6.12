#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Test MT6878 power reference ownership and IR sizing without peripherals."""
from pathlib import Path
import subprocess
import tempfile

soc = Path("drivers/soc/mediatek/mtk-scpsys-bringup.c").read_text()
ir = Path("drivers/misc/mediatek/irtx/mtk_irtx_pwm.c").read_text()
test = r"""
#include <assert.h>
#include <errno.h>
#include <stdint.h>
#include <limits.h>
typedef uint32_t u32;
typedef uint64_t u64;
struct device { int of_node; };
struct platform_device { struct device dev; };
static int fail, enabled, held, drops;
static void (*cleanup)(void *);
static int of_property_read_u32(int n, const char *key, u32 *v) {
    if (n < 0) return -EINVAL;
    *v=n;
    return 0;
}
static int devm_pm_runtime_enable(struct device *dev) {
    if (fail==1) return -EIO;
    enabled++;
    return 0;
}
static int pm_runtime_resume_and_get(struct device *dev) {
    assert(enabled==1);
    if (fail==2) return -EIO;
    held++;
    return 0;
}
static void pm_runtime_put_sync(void *dev) { assert(held==1); held--; drops++; }
static int devm_add_action_or_reset(struct device *dev, void (*fn)(void *), void *arg) {
    assert(held==1 && dev==arg);
    if (fail==3) { fn(arg); return -ENOMEM; }
    cleanup=fn;
    return 0;
}
""" + soc[soc.index("static void scpsys_drop_reference"):soc.index("static const struct of_device_id")]
test += ir[ir.index("#define IRTX_PWM_CLOCK"):ir.index("static struct pwm_spec_config")]
test += r"""
#define U16_MAX UINT16_MAX
#define USEC_PER_SEC 1000000U
#define NSEC_PER_SEC 1000000000U
#define ALIGN(x,y) (((x)+(y)-1)&~((y)-1))
#define BITS_PER_BYTE 8
#define DIV_ROUND_CLOSEST_ULL(x,y) (((u64)(x)+(y)/2)/(y))
#define DIV_ROUND_UP_ULL(x,y) (((u64)(x)+(y)-1)/(y))
struct rc_dev { struct mtk_pwm_ir *priv; };
static int bytes(struct mtk_pwm_ir *pwm_ir, unsigned int *txbuf, int count) {
    int h_l_period,i,buf_size;
    u64 bits=0,total_time;
""" + ir[ir.index("	if (!pwm_ir->cycle"):ir.index("	wave_vir = dma_alloc_coherent")]
test += "return buf_size;\n}\n" + ir[ir.index("static int mtk_pwm_ir_set_duty_cycle"):ir.index("static int mtk_pwm_ir_probe")]
test += r"""
int main(void) {
    for (int prop=-1;prop<=2;prop++) {
        for (fail=0;fail<=3;fail++) {
            struct platform_device p={{prop}};
            cleanup=0; enabled=held=drops=0;
            int rc=pd_post_ao_probe(&p);
            assert((rc<0)==(fail==1 || (prop==1 && fail)));
            assert(held==(prop==1 && !fail));
            if (cleanup) cleanup(&p.dev);
            assert(!held && drops==(prop==1 && (!fail || fail==3)));
        }
    }
    struct mtk_pwm_ir ir={0};
    struct rc_dev rc={&ir};
    unsigned int pulses[]={500,500}, big[]={UINT_MAX}, tiny[]={2};
    assert(bytes(&ir,pulses,2)==-EINVAL);
    assert(mtk_pwm_ir_set_carrier(&rc,0)==-EINVAL);
    assert(!mtk_pwm_ir_set_carrier(&rc,38000));
    assert(bytes(&ir,pulses,2)==-EINVAL);
    assert(mtk_pwm_ir_set_duty_cycle(&rc,0)==-EINVAL);
    assert(mtk_pwm_ir_set_duty_cycle(&rc,50)==-EOPNOTSUPP);
    assert(!mtk_pwm_ir_set_duty_cycle(&rc,33));
    assert(bytes(&ir,pulses,2)==16);
    assert(bytes(&ir,big,1)==-EMSGSIZE && bytes(&ir,tiny,1)==-EINVAL);
    ir.carrier=UINT_MAX;
    assert(bytes(&ir,pulses,2)==-EINVAL);
    ir.carrier=1;
    assert(bytes(&ir,pulses,2)==-ERANGE);
}
"""
with tempfile.TemporaryDirectory() as tmp:
    exe = Path(tmp) / "power"
    subprocess.run(["cc", "-std=c11", "-Wall", "-Werror", "-x", "c", "-", "-o", exe],
                   input=test, text=True, check=True)
    subprocess.run([exe], check=True)
print("Verified 16 power-domain ownership cases and IR PWM sizing")
