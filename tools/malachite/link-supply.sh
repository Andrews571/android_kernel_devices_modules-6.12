#!/bin/bash
# SPDX-License-Identifier: GPL-2.0
set -euo pipefail
kernel=$(realpath "$1")
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
sources=(
    drivers/soc/mediatek/mtk-pmic-wrap.c
    drivers/mfd/mtk-spmi-pmic.c
    drivers/spmi/spmi-mtk-mpu.c
    drivers/regulator/mt{6315,6363,6369}-regulator.c
    drivers/phy/mediatek/phy-mtk-ufs.c
)
cp drivers/spmi/{spmi-mtk-pmif-core,spmi-mtk-debug}.c "$out/"
cp "${sources[@]}" "$out/"
files=("${sources[@]##*/}")
files+=(spmi-mtk-pmif.c)
cat > "$out/Kbuild" <<EOF
LINUXINCLUDE := -I$PWD/include -I$PWD/include/uapi \$(LINUXINCLUDE)
ccflags-y += -I$PWD/drivers/misc/mediatek/include -I$PWD/drivers/spmi -I$PWD/drivers/regulator
ccflags-y += -DCONFIG_DEVICE_MODULES_MTK_PMIC_WRAP_MODULE=1 -DCONFIG_DEVICE_MODULES_SPMI_MTK_PMIF_MODULE=1 -DCONFIG_MFD_MTK_SPMI_PMIC_MODULE=1
ccflags-y += -I$PWD/drivers/ufs -I$PWD/drivers/ufs/vendor -I$kernel/drivers/ufs/core -I$kernel/drivers/ufs/host -I$PWD/drivers/char/rpmb
ccflags-y += -DCONFIG_UFS_MEDIATEK_INTERNAL=1 -DCONFIG_DEVICE_MODULES_SCSI_UFS_MEDIATEK_MODULE=1
CFLAGS_spmi-mtk-pmif-core.o += -DCONFIG_MTK_AEE_FEATURE_MODULE=1
spmi-mtk-pmif-y := spmi-mtk-pmif-core.o spmi-mtk-debug.o
obj-m := ${files[*]/%.c/.o}
EOF
make -C "$kernel" ARCH=arm64 LLVM=1 -j3 -k M="$out" KBUILD_EXTRA_SYMBOLS="$MALACHITE_EXPORTS/early.symvers $MALACHITE_EXPORTS/gpu.symvers" modules
for file in "${files[@]}"; do
    ko=$out/${file%.c}.ko
    llvm-readelf -h "$ko" | grep AArch64
    llvm-readelf -SW "$ko" | grep __versions
    test "$(modinfo -F vermagic "$ko" | cut -d' ' -f1)" = "$(cat "$kernel/include/config/kernel.release")"
    echo "$(basename "$ko") depends on $(modinfo -F depends "$ko")"
done
modinfo -F alias "$out/spmi-mtk-pmif.ko" | grep -F 'mediatek,mt6878-spmi'
modinfo -F alias "$out/spmi-mtk-mpu.ko" | grep -F 'mediatek,mt6878-spmi-pmif-mpu'
modinfo -F alias "$out/phy-mtk-ufs.ko" | grep -F 'mediatek,mt8183-ufsphy'
grep -F 'compatible = "mediatek,mt8183-ufsphy"' arch/arm64/boot/dts/mediatek/mt6878.dts
python3 tools/malachite/drm/audit.py collect "$out"
cp "$out/Module.symvers" "$MALACHITE_EXPORTS/supply.symvers"
