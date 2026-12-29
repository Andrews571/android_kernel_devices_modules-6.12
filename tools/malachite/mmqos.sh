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
# MT6878 has no MMMC platform backend or matching DT node. Keep VCP enabled.
if grep -Eq '^CONFIG_MTK_MM_MONITOR=(y|m)$' "$kernel/.config"; then
    echo "Unexpected MMMC provider in the ACK configuration" >&2
    exit 1
fi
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
for key in INTERCONNECT_MTK_MMQOS_MT6878 MTK_MMQOS_VCP MTK_MMDVFS MTK_MMDVFS_VCP MTK_DRAMC MTK_EMI MTK_TINYSYS_VCP_SUPPORT MTK_TINYSYS_VCP_V2_SUPPORT MTK_QOS_FRAMEWORK; do
    grep -qx "CONFIG_$key=m" "$config" || { echo "Missing CONFIG_$key=m" >&2; exit 1; }
    echo "ccflags-y += -DCONFIG_${key}_MODULE=1" >> "$out/Kbuild"
done
make -C "$kernel" ARCH=arm64 LLVM=1 -j3 -k M="$out" mmqos-common.o mmqos-mt6878.o
if [[ ${2:-} == --link ]]; then
    cp "$m/vcp/rv/vcp_status.c" "$out/"
    cp "$m/mmdebug/mtk-mmdebug-vcp-stub.c" drivers/soc/mediatek/mtk-mmdvfs-v3.c "$out/"
    cat >> "$out/Kbuild" <<EOF
ccflags-y += -I$PWD/drivers/clk/mediatek -I$PWD/drivers/iommu/arm/arm-smmu-v3
ccflags-y += -I$m/mmdebug -I$m/iommu -DCONFIG_MTK_MMDEBUG_MODULE=1
obj-m += vcp_status.o mtk-mmdebug-vcp-stub.o mtk-mmdvfs-v3.o
EOF
    providers=("$MALACHITE_EXPORTS"/{gpu,early,cmdq,ged,supply,dvfsrc,power}.symvers)
    make -C "$kernel" ARCH=arm64 LLVM=1 -j3 -k M="$out" KBUILD_EXTRA_SYMBOLS="${providers[*]}" modules
    for ko in "$out"/*.ko; do
        llvm-readelf -h "$ko" | grep AArch64
        test "$(modinfo -F vermagic "$ko" | cut -d' ' -f1)" = "$(cat "$kernel/include/config/kernel.release")"
        echo "$(basename "$ko") depends on $(modinfo -F depends "$ko")"
    done
    awk '$3 ~ /\/vcp_status$/ {print}' "$out/Module.symvers" > "$MALACHITE_EXPORTS/vcp-status.symvers"
    cp "$out/Module.symvers" "$MALACHITE_EXPORTS/mmqos.symvers"
    grep -w vcp_set_fp "$MALACHITE_EXPORTS/vcp-status.symvers"
    python3 tools/malachite/drm/audit.py collect "$out"
fi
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
