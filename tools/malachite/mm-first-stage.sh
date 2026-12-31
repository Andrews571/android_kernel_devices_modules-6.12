#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
# The MT6878 runtime-PM trial uses no HWCCF voting and no userdebug controls.
set -euo pipefail
k=$(realpath "$1")
out=$(realpath "$2")
m=$PWD/drivers/misc/mediatek
cp "$m/mminfra"/mtk-mminfra-{debug,util}.c "$out/"
cat > "$out/Kbuild" <<END
LINUXINCLUDE := -I$PWD/include -I$PWD/include/uapi \$(LINUXINCLUDE)
ccflags-y += -I$m/mminfra -I$m/smi -I$m/cmdq/mailbox -I$m/tinysys_scmi -I$m/slbc -I$m/iommu
ccflags-y += -I$m/vcp/rv_v2 -I$m/vcp/include -I$m/include -I$m/include/mt-plat -I$m/mmp -I$m/aee
ccflags-y += -I$PWD/drivers/clk/mediatek -I$PWD/include/soc/mediatek -I$PWD/drivers/soc/mediatek
ccflags-y += -DCONFIG_MTK_MMINFRA_MODULE=1 -DCONFIG_MTK_MMINFRA_VCP_MODULE=1
ccflags-y += -DCONFIG_DEVICE_MODULES_MTK_SMI_MODULE=1 -DCONFIG_DEVICE_MODULES_MTK_DEVAPC_MODULE=1 -DCONFIG_DEVAPC_ARCH_MULTI_MODULE=1
ccflags-y += -DCONFIG_MTK_TINYSYS_SCMI_MODULE=1 -DCONFIG_MTK_TINYSYS_VCP_SUPPORT_MODULE=1 -DCONFIG_MTK_TINYSYS_VCP_V2_SUPPORT_MODULE=1
ccflags-y += -DCONFIG_MTK_CMDQ_MBOX_EXT_MODULE=1 -DCONFIG_MTK_AEE_FEATURE_MODULE=1 -DCONFIG_MTK_AEE_AED_MODULE=1
obj-m := mtk-mminfra-debug.o mtk-mminfra-util.o
END
if grep -Eq '^CONFIG_MTK_(HWCCF|MMINFRA_DEBUG)=[ym]' "$k/.config"; then
    echo "Review MMInfra configuration for this target" >&2
    exit 1
fi
make -C "$k" ARCH=arm64 LLVM=1 -j3 M="$out" KBUILD_EXTRA_SYMBOLS="$out/../providers.symvers" modules
