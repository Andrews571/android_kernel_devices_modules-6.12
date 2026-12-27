#!/bin/bash
# SPDX-License-Identifier: GPL-2.0
# Cross-build UFS and inventory remaining providers without accessing a device.
set -euo pipefail
kernel=$(realpath "$1")
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
test -s "$kernel/Module.symvers"
m=$PWD/drivers/misc/mediatek
cfg=arch/arm64/configs/mgk_64_k612_defconfig
cp drivers/ufs/ufs-mediatek{,-mimic,-sysfs,-mbrain,-dbg,-rpmb,-ise,-btag}.c "$out/"
cp drivers/char/rpmb/core.c "$out/"
cat > "$out/Kbuild" <<EOF
LINUXINCLUDE := -I$PWD/include -I$PWD/include/uapi \$(LINUXINCLUDE)
ccflags-y += -I$PWD/drivers/ufs -I$PWD/drivers/ufs/vendor -I$PWD/drivers/char/rpmb -I$PWD/drivers/clk/mediatek
ccflags-y += -I$m/include -I$m/include/mt-plat -I$m/blocktag -I$m/power_throttling
ccflags-y += -I$kernel/drivers/ufs -I$kernel/drivers/ufs/core -I$kernel/drivers/ufs/host -I$kernel/drivers/devfreq -I$kernel/kernel -I$kernel/include/ufs
ccflags-y += -DCONFIG_UFS_MEDIATEK_INTERNAL=1
obj-m := rpmb.o ufs-mediatek-mod.o ufs-mediatek-dbg.o
rpmb-y := core.o
CFLAGS_ufs-mediatek-dbg.o += -DCONFIG_MTK_AEE_FEATURE_MODULE=1
ufs-mediatek-mod-y := ufs-mediatek.o ufs-mediatek-sysfs.o ufs-mediatek-mimic.o ufs-mediatek-mbrain.o ufs-mediatek-btag.o ufs-mediatek-rpmb.o ufs-mediatek-ise.o
EOF
if grep -qx CONFIG_RPMB_INTF_DEV=y "$cfg"; then
    cp drivers/char/rpmb/cdev.c "$out/"
    echo 'rpmb-y += cdev.o' >> "$out/Kbuild"
    echo 'ccflags-y += -DCONFIG_RPMB_INTF_DEV=1' >> "$out/Kbuild"
fi
grep -qx CONFIG_UFS_MEDIATEK_INTERNAL=y "$cfg"
for key in DEVICE_MODULES_SCSI_UFS_MEDIATEK SCSI_UFS_MEDIATEK_DBG MTK_RPMB MTK_BLOCK_IO_TRACER MTK_ISE_MBOX MTK_ISE_LPM_SUPPORT; do
    grep -qx "CONFIG_$key=m" "$cfg"
    echo "ccflags-y += -DCONFIG_${key}_MODULE=1" >> "$out/Kbuild"
done
objects=(rpmb.o ufs-mediatek-mod.o ufs-mediatek-dbg.o)
make -C "$kernel" ARCH=arm64 LLVM=1 -j3 -k M="$out" "${objects[@]}"
for unit in "${objects[@]}"; do
    llvm-readelf -h "$out/$unit" | grep AArch64
    llvm-nm -u -j "$out/$unit" >> "$out/uses"
    llvm-nm -g --defined-only -j "$out/$unit" >> "$out/local"
done
strings "$out/ufs-mediatek-mod.o" | grep -F 'mediatek,mt8183-ufshci'
export LC_ALL=C
sort -u "$out/uses" > "$out/imports"
{ cat "$out/local"; awk '{print $2}' "$kernel/Module.symvers" "$MALACHITE_EXPORTS"/*.symvers; } | sort -u > "$out/providers"
comm -23 "$out/imports" "$out/providers" > "$out/pending"
echo 'UFS external imports outside the current provider inventory'
cat "$out/pending"
wc -l "$out/imports" "$out/pending"
