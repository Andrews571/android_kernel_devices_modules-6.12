#!/bin/bash
# SPDX-License-Identifier: GPL-2.0
# Cross-build UFS and MMC and inventory remaining providers without accessing a device.
set -euo pipefail
kernel=$(realpath "$1")
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
test -s "$kernel/Module.symvers"
m=$PWD/drivers/misc/mediatek
cfg=arch/arm64/configs/mgk_64_k612_defconfig
cp drivers/ufs/ufs-mediatek{,-mimic,-sysfs,-mbrain,-dbg,-rpmb,-ise,-btag}.c "$out/"
cp drivers/mmc/host/{mtk-mmc,mtk-mmc-dbg,cqhci-core,cqhci-crypto}.c "$out/"
# Standalone RPMB provider check. No assumption about the target ROM's TEE backend.
cp drivers/char/rpmb/{core,rpmb-mtk}.c "$out/"
cp "$m/blocktag"/blocktag-{mictx,core,earaio,ufs,mmc,fuse-trace}.c "$out/"
# MT6878 exposes scmi-ise. Use the SCMI backend used by the 6.1 Makefile.
grep -q 'scmi-ise =' arch/arm64/boot/dts/mediatek/mt6878.dts
cp drivers/soc/mediatek/mtk-dvfsrc.c "$out/"
cp drivers/mailbox/mtk-ise-mailbox.c "$m/ise_lpm/ise_lpm.c" "$out/"
cat > "$out/Kbuild" <<EOF
LINUXINCLUDE := -I$PWD/include -I$PWD/include/uapi \$(LINUXINCLUDE)
ccflags-y += -I$PWD/drivers/ufs -I$PWD/drivers/ufs/vendor -I$PWD/drivers/char/rpmb -I$PWD/drivers/clk/mediatek
ccflags-y += -I$m/include -I$m/include/mt-plat -I$m/blocktag -I$m/power_throttling
ccflags-y += -I$kernel/drivers/ufs -I$kernel/drivers/ufs/core -I$kernel/drivers/ufs/host -I$kernel/drivers/devfreq -I$kernel/kernel -I$kernel/include/ufs
ccflags-y += -DCONFIG_UFS_MEDIATEK_INTERNAL=1
obj-m := mtk-mmc.o mtk-mmc-dbg.o cqhci.o
cqhci-y := cqhci-core.o
cqhci-\$(CONFIG_MMC_CRYPTO) += cqhci-crypto.o
ccflags-y += -I$kernel/drivers/mmc
obj-m += rpmb-mtk.o rpmb.o ufs-mediatek-mod.o ufs-mediatek-dbg.o
rpmb-y := core.o
ccflags-y += -I$PWD/include/linux/soc/mediatek -I$m/tinysys_scmi -I$m/ise_lpm -I$PWD/drivers/mailbox
obj-m += mtk-dvfsrc.o mtk-ise-mailbox.o ise_lpm.o
obj-m += blocktag.o
blocktag-y := blocktag-mictx.o blocktag-core.o blocktag-earaio.o blocktag-ufs.o blocktag-mmc.o blocktag-fuse-trace.o
ccflags-y += -I$m/aee/mrdump -I$kernel/fs/fuse -I$kernel/drivers/mmc/core -I$PWD/drivers/mmc/host -I$kernel/drivers/mmc/host -I$kernel/include/scsi
ccflags-y += -DCONFIG_MTK_FUSE_TRACER=1
CFLAGS_ise_lpm.o += -DCONFIG_MTK_TINYSYS_SCMI_MODULE=1
ufs-mediatek-mod-y := ufs-mediatek.o ufs-mediatek-sysfs.o ufs-mediatek-mimic.o ufs-mediatek-mbrain.o ufs-mediatek-btag.o ufs-mediatek-rpmb.o ufs-mediatek-ise.o
EOF
if grep -qx CONFIG_RPMB_INTF_DEV=y "$cfg"; then
    cp drivers/char/rpmb/cdev.c "$out/"
    echo 'rpmb-y += cdev.o' >> "$out/Kbuild"
    echo 'ccflags-y += -DCONFIG_RPMB_INTF_DEV=1' >> "$out/Kbuild"
fi
grep -qx CONFIG_MTK_TINYSYS_SCMI=m "$cfg"
grep -qx CONFIG_UFS_MEDIATEK_INTERNAL=y "$cfg"
for key in DEVICE_MODULES_SCSI_UFS_MEDIATEK SCSI_UFS_MEDIATEK_DBG MTK_RPMB MTK_BLOCK_IO_TRACER MTK_ISE_MBOX MTK_ISE_LPM_SUPPORT DEVICE_MODULES_MMC_DEBUG DEVICE_MODULES_MMC_CQHCI DEVICE_MODULES_MMC_MTK_PRO MTK_AEE_FEATURE MTK_AEE_IPANIC MTK_DVFSRC; do
    grep -qx "CONFIG_$key=m" "$cfg"
    echo "ccflags-y += -DCONFIG_${key}_MODULE=1" >> "$out/Kbuild"
done
objects=(rpmb-mtk.o mtk-mmc.o mtk-mmc-dbg.o cqhci.o rpmb.o ufs-mediatek-mod.o ufs-mediatek-dbg.o blocktag.o mtk-ise-mailbox.o ise_lpm.o mtk-dvfsrc.o)
make -C "$kernel" ARCH=arm64 LLVM=1 -j3 -k M="$out" "${objects[@]}"
for unit in "${objects[@]}"; do
    llvm-readelf -h "$out/$unit" | grep AArch64
    llvm-nm -u -j "$out/$unit" >> "$out/uses"
    llvm-nm -g --defined-only -j "$out/$unit" >> "$out/local"
done
strings "$out/mtk-mmc.o" | grep -F 'mediatek,mt6878-mmc'
strings "$out/ufs-mediatek-mod.o" | grep -F 'mediatek,mt8183-ufshci'
strings "$out/mtk-dvfsrc.o" | grep -F 'mediatek,mt6878-dvfsrc'
export LC_ALL=C
sort -u "$out/uses" > "$out/imports"
{ cat "$out/local"; awk '{print $2}' "$kernel/Module.symvers" "$MALACHITE_EXPORTS"/*.symvers; } | sort -u > "$out/providers"
comm -23 "$out/imports" "$out/providers" > "$out/pending"
echo 'UFS external imports outside the current provider inventory'
cat "$out/pending"
wc -l "$out/imports" "$out/pending"
if grep -qvx __this_module "$out/pending"; then
    git grep -nF -f "$out/pending" -- drivers | grep 'EXPORT_SYMBOL' | head -60 || true
fi

providers=("$MALACHITE_EXPORTS"/{gpu,early,cmdq,ged,supply}.symvers)
make -C "$kernel" ARCH=arm64 LLVM=1 -j3 -k M="$out" KBUILD_EXTRA_SYMBOLS="${providers[*]}" modules
for ko in "$out"/*.ko; do
    llvm-readelf -h "$ko" | grep AArch64
    llvm-readelf -SW "$ko" | grep __versions
    test "$(modinfo -F vermagic "$ko" | cut -d' ' -f1)" = "$(cat "$kernel/include/config/kernel.release")"
    echo "$(basename "$ko") depends on $(modinfo -F depends "$ko")"
done
python3 tools/malachite/drm/audit.py collect "$out"
