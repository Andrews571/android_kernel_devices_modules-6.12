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
