#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
# Test-only MT6878 binding. Never put both DPC implementations on one load list.
set -euo pipefail
kernel=$1
v2=$2
symbols=$3
dest=$4
src=$PWD/drivers/gpu/drm/mediatek/dpc/dpc_v1
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
python3 - "$src" "$work" <<'PY'
from pathlib import Path
import re, sys
src, dest = map(Path, sys.argv[1:])
driver = (src/"mtk_dpc_driver.c").read_text()
names = re.findall(r'"([^"]+)"', driver.split("reg_names[DPC_SYS_REGS_CNT] = {",1)[1].split("};",1)[0])
expected = "DPC_BASE VLP_BASE SPM_BASE hw_vote_status vdisp_dvsrc_debug_sta_7 dvfsrc_en dvfsrc_debug_sta_1 mminfra_hangfree".split()
old = '"mediatek,mt6878-disp-dpc-v1"'
if names != expected or driver.count(old) != 1 or "mt6878_get_sys_status" not in driver:
    raise ValueError("unexpected DPC v1 binding")
(dest/"mtk_dpc_driver.c").write_text(driver)
PY
patch --batch --fuzz=0 -p1 -d "$work" < tools/malachite/dpc-mt6878.patch
python3 tools/malachite/test-dpc1.py "$work/mtk_dpc_driver.c"
cp "$src/mtk_dpc_mmp.c" "$work/"
grep -E '^(LINUXINCLUDE|ccflags-y) ' "$v2/Kbuild" | sed 's@/dpc/dpc_v2@/dpc/dpc_v1@g' > "$work/Kbuild"
grep -qx CONFIG_MTK_MMDVFS_VCP=m arch/arm64/configs/mgk_64_k612_defconfig
cat >> "$work/Kbuild" <<'END'
ccflags-y += -DCONFIG_MTK_MMDVFS_VCP_MODULE=1
obj-m := mtk_dpc.o
mtk_dpc-y := mtk_dpc_driver.o mtk_dpc_mmp.o
END
awk '$2 == "mdp_dpc_register"' "$v2/Module.symvers" > "$work/mdp.symvers"
test -s "$work/mdp.symvers"
make -C "$kernel" ARCH=arm64 LLVM=1 M="$work" -j3 KBUILD_EXTRA_SYMBOLS="$symbols $work/mdp.symvers" modules
modinfo -F alias "$work/mtk_dpc.ko" | grep -Fx 'of:N*T*Cmediatek,mt6878-disp-dpc'
python3 tools/malachite/dpc-abi.py "$kernel" "$work" "$symbols" "$dest"
