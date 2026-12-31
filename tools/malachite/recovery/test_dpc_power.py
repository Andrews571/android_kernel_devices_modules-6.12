# SPDX-License-Identifier: GPL-2.0-only
"""Host checks for the DPC1 capability mask seen in the merged O16U board."""
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

class Power(unittest.TestCase):
    def test_vidle_masks(self):
        tools = Path(__file__).resolve().parents[1]
        root = tools.parents[1]/"drivers/gpu/drm/mediatek/dpc"
        d = root/"dpc_v1"
        common = (root/"mtk_dpc.h").read_text()
        regs = (d/"mtk_dpc_internal.h").read_text()
        defs = (d/"mtk_dpc_v1.h").read_text()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"mtk_dpc_driver.c"
            path.write_bytes((d/path.name).read_bytes())
            subprocess.run(["patch","--batch","--fuzz=0","-p1","-d",tmp,
                            "-i",tools/"dpc-mt6878.patch"],check=True)
            drv = path.read_text()
            def extract(text,marker):
                pos = text.index(marker)
                return text[pos:text.index("\n}",pos)+2]+";\n"
            src = r"""
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <assert.h>
typedef uint32_t u32;
#define BIT(n) (1U << (n))
#define U32_MAX UINT32_MAX
#define DPCERR(...)
#define DPCDUMP(...)
#define mtk_dpc_dump_caps() ((void)0)
"""
            for tag in ("mtk_panel_type","mtk_dpc_subsys","mtk_dpc_disp_vidle"):
                src += extract(common,"enum "+tag+" {")
            src += extract(regs,"enum mtk_dpc_vidle_cap_id {")
            src += "\n".join(re.findall(r"^#define (?:DPC_\w+_(?:DISP|MML)_MASK\s+BIT\(\d+\)|MTK_DPC_OF_(?:DISP|MML)_SUBSYS\(id\).*|mtk_dpc_support_cap\(id\).*)$",
                                         regs+"\n"+defs+"\n"+drv,re.M))
            src += r"""
static int cmd, video;
static struct {
    u32 vidle_mask;
    int *disp_cmd_dt_usage, *mml_cmd_dt_usage, *disp_vdo_dt_usage, *mml_vdo_dt_usage;
} board={0x43e,&cmd,&cmd,&video,&video}, *g_priv=&board;
static enum mtk_panel_type g_panel_type=PANEL_TYPE_COUNT;
static int *g_disp_dt_usage, *g_mml_dt_usage;
"""
            src += extract(drv,"static unsigned int mtk_dpc_get_vidle_mask(")
            src += extract(drv,"static void dpc_init_panel_type_v1(")
            src += r"""
int main(void) {
    for (int mode=0;mode<2;mode++) {
        board.vidle_mask=0x43e;
        dpc_init_panel_type_v1(mode);
        assert(g_disp_dt_usage==(mode ? &video : &cmd) && g_mml_dt_usage==g_disp_dt_usage);
        assert(board.vidle_mask==0x43e && !mtk_dpc_support_cap(DPC_VIDLE_MTCMOS_OFF));
        assert(mtk_dpc_get_vidle_mask(DPC_SUBSYS_DISP,true)==0xe0);
        assert(mtk_dpc_get_vidle_mask(DPC_SUBSYS_MML,true)==0xe0);
        assert(mtk_dpc_get_vidle_mask(DPC_SUBSYS_DISP,false)==U32_MAX);
        assert(mtk_dpc_get_vidle_mask(DPC_SUBSYS_MML,false)==U32_MAX);
    }
    for (u32 c=0;c<2048;c++) {
        board.vidle_mask=c;
        u32 mask = (!(c&2) ? 3U:0U) | (!(c&16) ? 4U:0U) | (!(c&8) ? 8U:0U)
                 | (!(c&32) ? 16U:0U) | (((~c)>>2)&0xe0);
        assert(mtk_dpc_get_vidle_mask(DPC_SUBSYS_DISP,true)==mask);
        assert(mtk_dpc_get_vidle_mask(DPC_SUBSYS_MML,true)==mask);
    }
}
"""
            exe = Path(tmp)/"test"
            subprocess.run(["cc","-Wall","-Werror","-std=gnu11","-fsanitize=undefined",
                            "-fno-sanitize-recover=all","-x","c","-","-o",exe],
                           input=src,text=True,check=True)
            subprocess.run([exe],check=True)
