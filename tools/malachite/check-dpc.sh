#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
# Compile-only evidence for the display chain missing from both ramdisks.
# No modules_install, load list changes or fallback providers.
set -euo pipefail
kernel=$(realpath "$1")
flags=$(realpath "$2")
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
m=$PWD/drivers/misc/mediatek
g=$PWD/drivers/gpu/drm/mediatek
d=$g/dpc/dpc_v2
grep -Fq '"mediatek,mt6878-disp-dpc"' "$d/mtk_dpc_driver.c"
cp "$d"/{mtk_dpc_driver,mtk_dpc_mmp,mtk_vdisp,mtk_vdisp_avs}.c "$out/"
cp "$m/mdp"/{mdp_mt6878,mdp_driver,mdp_ioctl_ex,mdp_common,cmdq_record,cmdq_virtual,cmdq_device,mdp_event_common,cmdq_subsys_common,cmdq_helper_ext,cmdq_mmp,mdp_fence,mdp_dpc,cmdq_helper_inf}.c "$out/"
# Reuse the object job's ACK and vendor include paths, not its object list.
grep -E '^(LINUXINCLUDE|ccflags-y) ' "$flags" > "$out/Kbuild"
cat >> "$out/Kbuild" <<KBUILD
ccflags-y += -I$d -I$m/mdp -I$PWD/drivers/soc/mediatek -I$m/mme -I$m/vcp/rv
ccflags-y += -DDISP_VIDLE_ENABLE -DCONFIG_MTK_MDP_MODULE=1 -DCONFIG_MTK_MMPROFILE_SUPPORT=1
obj-m := mtk_dpc_v2.o mtk_vdisp_v2.o mdp_drv_mt6878.o cmdq_helper_inf.o
ccflags-y += -DCMDQ_AEE_READY -DCMDQ_LARGE_MAX_FIRSTERROR_BUFFER -DMET_USER_EVENT_SUPPORT
ccflags-y += -DCONFIG_INTERCONNECT_MTK=1 -DCONFIG_INTERCONNECT_MTK_EXTENSION_MODULE=1
ccflags-y += -I$m/cmdq/virtio -I$m/cmdq/secure -I$m/mtk-interconnect -I$PWD/drivers/dma-buf/heaps
mdp_drv_mt6878-y := mdp_mt6878.o mdp_driver.o mdp_ioctl_ex.o mdp_common.o cmdq_record.o cmdq_virtual.o cmdq_device.o mdp_event_common.o cmdq_subsys_common.o cmdq_helper_ext.o cmdq_mmp.o mdp_fence.o mdp_dpc.o
mtk_dpc_v2-y := mtk_dpc_driver.o mtk_dpc_mmp.o
mtk_vdisp_v2-y := mtk_vdisp.o mtk_vdisp_avs.o
KBUILD
objects=(mtk_dpc_v2.o mtk_vdisp_v2.o mdp_drv_mt6878.o cmdq_helper_inf.o)
make -C "$kernel" ARCH=arm64 LLVM=1 -j3 -k M="$out" "${objects[@]}"
cd "$out"
for file in "${objects[@]}"; do
    llvm-readelf -h "$file" | grep AArch64
    llvm-nm -u -j "$file" | LC_ALL=C sort -u > "$file.imports"
    llvm-nm --defined-only -j "$file" > "$file.defined"
done
for pair in mdp_drv_mt6878:mdp_dpc_register mtk_vdisp_v2:mtk_vdisp_dpc_register; do
    grep -Fx "${pair#*:}" mtk_dpc_v2.o.imports
    grep -Fx "${pair#*:}" "${pair%:*}.o.defined"
done
for sym in mtk_vidle_register mml_dpc_register mtk_smi_dbg_register_pwr_ctrl_cb; do
    grep -Fx "$sym" mtk_dpc_v2.o.imports
done
echo "DPC v2 ARM64 object imports only. Full provider and board validation pending."
for file in "${objects[@]}"; do
    awk -v obj="$file" '{print "DISPLAY_NEED", obj, $1}' "$file.imports"
    awk -v obj="$file" '/^__ksymtab_/ {sub(/^__ksymtab_/, ""); print "DISPLAY_HAVE", obj, $1}' "$file.defined"
done
