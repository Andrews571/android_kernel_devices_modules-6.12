#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
# Use the pinned ACK and export records from real, independently checked ELFs.
set -euo pipefail
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
W=$PWD
M=$W/drivers/misc/mediatek
G=$W/drivers/gpu/drm/mediatek
kernel=$(realpath "$1")
xm=$(realpath "$2")
python3 tools/malachite/display-exports.py "$xm" "$work"
cat > "$work/flags" <<KBUILD
LINUXINCLUDE := -I$W/include -I$W/include/uapi \$(LINUXINCLUDE)
ccflags-y += -I$M/include -I$M/mtk-interconnect -I$M/cmdq/mailbox -I$G/mml -I$G/mediatek_v2 -I$G/dpc -I$M/smi -I$M/mmqos -I$M/mmdvfs
ccflags-y += -I$M/include/mt-plat -I$M/tinysys_scmi -I$W/drivers/clk/mediatek -I$M/aee -I$M/mmp -I$M/mminfra -I$M/iommu
ccflags-y += -I$M/vcp/rv_v2 -I$M/vcp/include -I$W/drivers/iommu -I$W/drivers/iommu/arm/arm-smmu-v3 -I$M/cmdq -I$M/cmdq/bridge
ccflags-y += -I$kernel/drivers/gpu/drm -I$kernel/drivers/gpu/drm/display -I$kernel/kernel -I$W/include/linux/soc/mediatek -I$W/include/soc/mediatek
ccflags-y += -DCONFIG_DEVICE_MODULES_MTK_SMI_MODULE=1 -DCONFIG_DEVICE_MODULES_DRM_MEDIATEK_MODULE=1 -DCONFIG_DRM_MEDIATEK_V2=1 -DCONFIG_MTK_DPC_MODULE=1 -DCONFIG_MTK_MML_MODULE=1 -DCONFIG_DRM_MEDIATEK_PANEL_MODULE=1 -DCONFIG_MMPROFILE_MODULE=1 -DCONFIG_MTK_MMDVFS_MODULE=1
ccflags-y += -DMML_STASH_SUPPORT=1 -DDRM_PARTIAL_UPDATE=1 -DDRM_RETRIGGER_ENABLE=1 -DDISP_MDP_COLOR_ON=1 -DDISP_STASH_ENABLE=1
ccflags-y += -DCONFIG_MTK_TINYSYS_VCP_SUPPORT_MODULE=1 -DCONFIG_MTK_TINYSYS_VCP_V2_SUPPORT_MODULE=1 -DCONFIG_MTK_CMDQ_MBOX_EXT_MODULE=1 -DCONFIG_MTK_AEE_FEATURE_MODULE=1 -DCONFIG_MTK_AEE_AED_MODULE=1
KBUILD
bash tools/malachite/check-dpc.sh "$kernel" "$work/flags" "$work/display.symvers" "$xm"
