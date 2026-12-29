#!/bin/bash
# SPDX-License-Identifier: GPL-2.0
# Keep the MT6878 IOMMU and its secure provider in the same modpost pass.
set -euo pipefail
kernel=$(realpath "$1")
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
m=$PWD/drivers/misc/mediatek
cfg=arch/arm64/configs/mgk_64_k612_defconfig
cp drivers/iommu/mtk_iommu.c "$m/iommu/iommu-secure.c" "$out/"
cat > "$out/Kbuild" <<EOF
LINUXINCLUDE := -I$PWD/include -I$PWD/include/uapi \$(LINUXINCLUDE)
ccflags-y += -I$PWD/drivers/iommu -I$PWD/drivers/iommu/arm/arm-smmu-v3 -I$kernel/drivers/iommu
ccflags-y += -I$m/include -I$m/include/mt-plat -I$m/iommu -I$m/smi -I$PWD/include/soc/mediatek
ccflags-y += -DCONFIG_DEVICE_MODULES_MTK_SMI_MODULE=1
obj-m := mtk_iommu.o iommu-secure.o
EOF
for key in DEVICE_MODULES_MTK_IOMMU MTK_IOMMU_MISC_DBG MTK_IOMMU_MISC_SECURE; do
    grep -qx "CONFIG_$key=m" "$cfg"
    echo "ccflags-y += -DCONFIG_${key}_MODULE=1" >> "$out/Kbuild"
done
providers=("$MALACHITE_EXPORTS"/{gpu,early,cmdq,ged,supply}.symvers)
make -C "$kernel" ARCH=arm64 LLVM=1 -j3 -k M="$out" KBUILD_EXTRA_SYMBOLS="${providers[*]}" modules
for compat in mt6878-apu-iommu0 mt6878-disp-iommu; do
    strings "$out/mtk_iommu.ko" | grep -Fx "mediatek,$compat"
done
for ko in "$out"/*.ko; do
    llvm-readelf -h "$ko" | grep AArch64
    llvm-readelf -SW "$ko" | grep __versions
    test "$(modinfo -F vermagic "$ko" | cut -d' ' -f1)" = "$(cat "$kernel/include/config/kernel.release")"
    echo "$(basename "$ko") depends on $(modinfo -F depends "$ko")"
done
python3 tools/malachite/drm/audit.py collect "$out"
cp "$out/Module.symvers" "$MALACHITE_EXPORTS/iommu.symvers"
