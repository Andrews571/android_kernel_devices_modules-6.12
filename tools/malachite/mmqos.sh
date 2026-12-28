#!/bin/bash
# SPDX-License-Identifier: GPL-2.0
# Build the vendor common object including VCP, plus the MT6878 consumer.
set -euo pipefail
kernel=$(realpath "$1")
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
m=$PWD/drivers/misc/mediatek
ic=$PWD/drivers/interconnect/mediatek
config=arch/arm64/configs/mgk_64_k612_defconfig
grep -qx CONFIG_INTERCONNECT_MTK=y "$config"
cp "$ic"/mmqos-{mtk,hrt,test,vcp,mmup,mt6878}.c "$out/"
cat > "$out/Kbuild" <<EOF
LINUXINCLUDE := -I$PWD/include -I$PWD/include/uapi \$(LINUXINCLUDE)
ccflags-y += -DCONFIG_INTERCONNECT_MTK=1 -DCONFIG_INTERCONNECT_MTK_EXTENSION_MODULE=1 -DCONFIG_INTERCONNECT_MTK_MMQOS_COMMON_MODULE=1 -I$ic -I$m/mtk-interconnect -I$m/include
ccflags-y += -I$PWD/drivers/iommu -I$PWD/drivers/soc/mediatek -I$kernel/drivers/interconnect
ccflags-y += -I$m/qos -I$m/vcp/include -I$m/vcp/rv -I$m/mmdvfs -I$m/mm_monitor
ccflags-y += -I$PWD/include/soc/mediatek -I$PWD/drivers/memory -I$m/smi
# Match the SMI module built explicitly in link-cmdq.sh.
ccflags-y += -DCONFIG_DEVICE_MODULES_MTK_SMI_MODULE=1
obj-m := mmqos-common.o mmqos-mt6878.o
mmqos-common-y := mmqos-mtk.o mmqos-hrt.o mmqos-test.o mmqos-vcp.o mmqos-mmup.o
EOF
for key in INTERCONNECT_MTK_MMQOS_MT6878 MTK_MMQOS_VCP MTK_MMDVFS MTK_MMDVFS_VCP MTK_DRAMC MTK_EMI MTK_MM_MONITOR MTK_TINYSYS_VCP_SUPPORT MTK_TINYSYS_VCP_V2_SUPPORT MTK_QOS_FRAMEWORK; do
    grep -qx "CONFIG_$key=m" "$config" || { echo "Missing CONFIG_$key=m" >&2; exit 1; }
    echo "ccflags-y += -DCONFIG_${key}_MODULE=1" >> "$out/Kbuild"
done
make -C "$kernel" ARCH=arm64 LLVM=1 -j3 -k M="$out" mmqos-common.o mmqos-mt6878.o
cd "$out"
for obj in mmqos-common.o mmqos-mt6878.o; do
    llvm-readelf -h "$obj" | grep AArch64
done
strings mmqos-mt6878.o | grep -Fx mediatek,mt6878-mmqos
llvm-nm -u -j mmqos-mt6878.o > consumer
llvm-nm --defined-only -j mmqos-common.o > common
for symbol in mtk_mmqos_v2_probe mtk_mmqos_remove; do
    grep -Fx "$symbol" consumer
    grep -Fx "$symbol" common
done
echo "MMQoS common external references"
llvm-nm -u -j mmqos-common.o | sort -u
