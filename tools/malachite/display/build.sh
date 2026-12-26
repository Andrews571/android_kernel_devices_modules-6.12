#!/bin/bash
# SPDX-License-Identifier: GPL-2.0
# Compile the board display drivers as an isolated group, preserving MI Disp.
set -euo pipefail
ref=$(realpath "$1")
kernel=$(realpath "$2")
test "$(git -C "$ref" rev-parse HEAD)" = 034b70b1cbe1bb56f134bcb9d462daaec89aec7b
root=$(mktemp -d)
trap 'rm -rf "$root"' EXIT
mkdir -p "$root/drivers/gpu"
cp -R "$ref/drivers/gpu/drm" "$root/drivers/gpu/"
ln -s "$ref/drivers/input" "$root/drivers/input"
patch -d "$root" -p1 --fuzz=0 --batch < tools/malachite/display/ack-6.12.patch
G=$root/drivers/gpu/drm/mediatek
M=$PWD/drivers/misc/mediatek
W=$PWD
cd "$G/../panel"
panels=(panel-o16u-{36-02-0b,42-02-0a,42-02-0d,44-0f-0c,virtual-default}-dsc-vdo)
objects=("${panels[@]/%/.o}")
for unit in mtk_panel_ext mtk_dsi mtk_mipi_tx mtk_disp_ovl mtk_disp_wdma; do
    cp "$G/mediatek_v2/$unit.c" .
    objects+=("$unit.o")
done
cat > Kbuild <<EOF
LINUXINCLUDE := -I$W/include -I$W/include/uapi -I$ref/include -I$ref/include/uapi \$(LINUXINCLUDE)
ccflags-y += -I$G/mediatek_v2 -I$G/mediatek_v2/mi_disp -I$G/mml -I$G/dpc
ccflags-y += -I$M/include -I$M/include/mt-plat -I$M/mtk-interconnect -I$M/cmdq/mailbox -I$M/smi -I$M/mmqos -I$M/mmdvfs
ccflags-y += -I$M/mminfra -I$M/mmp -I$M/spi_slave_drv -I$M/cmdq/bridge -I$M/clkbuf/src -I$M/base/power/include -I$M/pmic -I$W/drivers/iommu -I$W/drivers/devfreq -I$kernel/drivers/gpu/drm -I$kernel/drivers/gpu/drm/display -I$M/leds -I$M/iommu -I$W/sound/common -I$M/slbc -I$M/cmdq -I$M/vcp/rv_v2 -I$M/vcp/include -I$W/drivers/dma-buf/heaps -I$M/extcon
ccflags-y += -DCONFIG_MI_DISP=1 -DCONFIG_MTK_CMDQ_MBOX_EXT_MODULE=1 -DCONFIG_MTK_DEVINFO_MODULE=1 -DCONFIG_DEVICE_MODULES_MTK_SMI_MODULE=1 -DCONFIG_DEVICE_MODULES_DRM_MEDIATEK_MODULE=1 -DCONFIG_DRM_MEDIATEK_V2=1 -DCONFIG_MTK_DPC_MODULE=1 -DCONFIG_MTK_MML_MODULE=1 -DCONFIG_DRM_MEDIATEK_PANEL_MODULE=1 -DCONFIG_MMPROFILE_MODULE=1 -DCONFIG_MTK_MMDVFS_MODULE=1
obj-m := ${objects[*]}
EOF
make -C "$kernel" ARCH=arm64 LLVM=1 M="$PWD" -j3 -k "${objects[@]}"
for unit in "${objects[@]}"; do
    llvm-readelf -h "$unit" | grep AArch64
done
for panel in "${panels[@]}"; do
    id=${panel#panel-}
    strings "$panel.o" | grep -F "${id//-/_},lcm"
done
for panel in "${panels[@]:0:4}"; do
    llvm-nm --defined-only -j "$panel.o" > "$panel.symbols"
    for cb in panel_set_doze_brightness panel_hbm_fod_control panel_get_dynamic_fps; do
        grep -Fx "$cb" "$panel.symbols"
    done
done
for pair in mtk_dsi:dsi mtk_mipi_tx:mipi-tx mtk_disp_ovl:disp-ovl mtk_disp_wdma:disp-wdma; do
    strings "${pair%:*}.o" | grep -F "mediatek,mt6878-${pair#*:}"
done
llvm-nm -u -j "${objects[@]}" | sort -u | wc -l
