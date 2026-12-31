# SPDX-License-Identifier: GPL-2.0-only
"""Check resource and IRQ error propagation in the isolated two-IRQ MT6878 trial."""
from pathlib import Path
import subprocess
import sys
import tempfile

driver = Path(sys.argv[1]).read_text()
def body(name):
    a = driver.index("static int "+name+"(")
    return driver[a:driver.index("\n}", a)+2]

code = r"""
#include <stdbool.h>
#include <assert.h>
#include <errno.h>
#include <stddef.h>
#define DPC_SYS_REGS_CNT 8
#define DPC_BASE 0
#define VLP_BASE 1
#define IORESOURCE_MEM 1
#define IS_ERR_OR_NULL(x) (!(x))
#define IRQF_TRIGGER_NONE 0
#define IRQF_SHARED 1
#define DPCERR(...)
#define DPCFUNC(...)
#define mtk_dpc_disp_irq_handler 1
#define mtk_dpc_mml_irq_handler 2
#define dev_name(x) "dpc"
struct mtk_dpc { void *dev, *pdev, *sys_va[8]; int disp_irq,mml_irq,dpc_pa,vlp_pa; };
static void *dpc_base;
static int reg_names[]={0,1,2,3,4,5,6,7};
static int absent=-1, failed=-1;
static struct resource { int start; } res;
static struct resource *platform_get_resource_byname(void *p,int t,int n)
{ res.start=n+1; return n==absent ? NULL : &res; }
static int resource_size(struct resource *p) { return 4; }
static void *devm_ioremap(void *dev,int addr,int len)
{ return addr==failed+1 ? NULL : &res; }
static int count, irqs[2], errors[2], requests, writes;
static int platform_irq_count(void *p) { return count; }
static int platform_get_irq(void *p,int i) { return irqs[i]; }
static void dpc_enable_merge_irq(bool on) { assert(!on); writes++; }
static int devm_request_irq(void *dev,int n,int handler,int f,const char *s,void *p)
{ assert(n==irqs[requests] && handler==requests+1); return errors[requests++]; }
""" + body("dpc_res_init") + "\n" + body("dpc_irq_init") + r"""
static void test(int n,int a,int b,int x,int y,int ret,int calls) {
    struct mtk_dpc p={0};
    count=n; irqs[0]=a; irqs[1]=b; errors[0]=x; errors[1]=y; requests=writes=0;
    assert(dpc_irq_init(&p)==ret && requests==calls && writes==!!calls);
}
int main(void) {
    struct mtk_dpc p={0};
    for (int i=0;i<8;i++) {
        absent=i; assert(dpc_res_init(&p)==-ENODEV); absent=-1;
        failed=i; assert(dpc_res_init(&p)==-ENOMEM); failed=-1;
    }
    assert(!dpc_res_init(&p) && dpc_base && p.dpc_pa==1 && p.vlp_pa==2);
    test(-517,1,2,0,0,-517,0);
    test(0,1,2,0,0,-EINVAL,0);
    test(1,1,2,0,0,-EINVAL,0);
    test(3,1,2,0,0,-EINVAL,0);
    test(2,-517,2,0,0,-517,0);
    test(2,1,-517,0,0,-517,0);
    test(2,1,0,0,0,-EINVAL,0);
    test(2,1,2,-EBUSY,0,-EBUSY,1);
    test(2,1,2,0,-EBUSY,-EBUSY,2);
    test(2,1,2,0,0,0,2);
}
"""
with tempfile.TemporaryDirectory() as tmp:
    exe = Path(tmp)/"dpc"
    subprocess.run(["cc","-std=gnu11","-Wall","-Werror","-fsanitize=undefined",
                    "-fno-sanitize-recover=all","-x","c","-","-o",exe],
                   input=code,text=True,check=True)
    subprocess.run([exe],check=True)
print("DPC1 passed 17 resource cases and 10 IRQ cases")

# Exercise the patched notifier with both the observed no-domain board and
# a synthetic PM domain holding references owned by other users.
pm = r"""
#include <stdbool.h>
#include <assert.h>
#include <stdint.h>
typedef uint32_t u32;
struct notifier_block;
struct device { struct { int usage_count; } power; } dev;
struct state { struct device *pd_dev; bool skip_force_power; int skip_force_power_lock;
               u32 *sys_va[1]; } state, *g_priv=&state;
static int dbg_dpc_pm, fail, gets, puts_done;
#define DPCFUNC(...) ((void)cnt0)
#define DPCERR(...) ((void)0)
#define MMINFRA_HANG_FREE 0
#define atomic_read(p) (*(p))
#define readl(p) (*(p))
#define writel(v,p) (*(p)=(v))
#define spin_lock_irqsave(l,f) do { assert(!*(l)); *(l)=1; (f)=1; } while(0)
#define spin_unlock_irqrestore(l,f) do { assert(*(l) && (f)); *(l)=0; } while(0)
#define dpc_mmp(...) assert(!state.skip_force_power_lock)
#define PM_SUSPEND_PREPARE 1
#define PM_POST_SUSPEND 2
#define NOTIFY_OK 1
#define NOTIFY_DONE 0
static int pm_runtime_resume_and_get(struct device *d) {
    gets++;
    if (fail) return -1;
    d->power.usage_count++;
    return 0;
}
static void pm_runtime_put_sync(struct device *d) {
    assert(!state.skip_force_power_lock && d->power.usage_count>0);
    puts_done++;
    d->power.usage_count--;
}
static int pm_runtime_get_if_in_use(struct device *d) {
    if (!d->power.usage_count) return 0;
    d->power.usage_count++;
    return 1;
}
"""
for fn in ("dpc_pm_ctrl","dpc_pm_check_and_get","dpc_pm_notifier"):
    first = driver.index(fn+"(")
    pm += driver[driver.rindex("\nstatic ",0,first):driver.index("\n}",first)+2]+"\n"
pm += r"""
int main(void) {
    u32 reg=7;
    state.sys_va[0]=&reg;
    assert(!dpc_pm_ctrl(true,"test") && !dpc_pm_check_and_get());
    assert(!dpc_pm_ctrl(false,"test") && !gets && !puts_done && reg==7);
    for (int refs=-1;refs<=4;refs++) {
        state.pd_dev=refs<0 ? 0 : &dev;
        dev.power.usage_count=refs;
        for (int i=0;i<100;i++) {
            assert(dpc_pm_notifier(0,1,0)==1 && state.skip_force_power);
            assert(dpc_pm_notifier(0,1,0)==1 && state.skip_force_power);
            assert(!dpc_pm_notifier(0,99,0) && state.skip_force_power);
            assert(dpc_pm_notifier(0,2,0)==1 && !state.skip_force_power);
            assert(!state.skip_force_power_lock && dev.power.usage_count==refs);
        }
    }
    assert(!gets && !puts_done);
    fail=1;
    assert(dpc_pm_ctrl(true,"test") && reg==7 && dev.power.usage_count==4);
    fail=0;
    assert(!dpc_pm_ctrl(true,"test") && reg==6 && dev.power.usage_count==5);
    assert(!dpc_pm_ctrl(false,"test") && dev.power.usage_count==4);
    assert(dpc_pm_check_and_get() && dev.power.usage_count==5);
    assert(!dpc_pm_ctrl(false,"test") && dev.power.usage_count==4);
    dev.power.usage_count=0;
    assert(!dpc_pm_check_and_get() && gets==2 && puts_done==2);
}
"""
with tempfile.TemporaryDirectory() as tmp:
    exe=Path(tmp)/"pm"
    subprocess.run(["cc","-std=gnu11","-Wall","-Werror","-fsanitize=undefined",
                    "-fno-sanitize-recover=all","-x","c","-","-o",exe],
                   input=pm,text=True,check=True)
    subprocess.run([exe],check=True)
print("DPC1 preserved caller references over 600 simulated suspend cycles")
