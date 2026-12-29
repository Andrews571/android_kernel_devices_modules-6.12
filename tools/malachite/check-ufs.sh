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
# Build the MediaTek FF-A transport and Trustonic client from this tree.
tee=$PWD/drivers/tee/gud/700/MobiCoreDriver
cp -r "$tee" "$out/gud"
cp -r "$m/trusted_mem/ffa_v11" "$out/"
cp -r drivers/tee/teeperf "$out/perf"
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
obj-m := ffa_v11.o mcDrvModule-ffa.o teeperf.o
ffa_v11-y := ffa_v11/bus.o ffa_v11/driver.o ffa_v11/smccc.o
mcDrvModule-ffa-y := gud/admin.o gud/client.o gud/clientlib.o gud/clock.o gud/fastcall.o gud/ffa.o gud/iwp.o gud/logging.o gud/main.o gud/mcp.o gud/mmu.o gud/nq.o gud/protocol.o gud/protocol_be.o gud/protocol_fe.o gud/session.o gud/teeclientapi.o gud/user.o gud/vlx_be.o gud/vlx_common.o gud/vlx_fe.o gud/xen_be.o gud/xen_common.o gud/xen_fe.o gud/raite_be.o gud/raite_common.o gud/raite_fe.o
teeperf-y := perf/main.o perf/user.o
ccflags-y += -I$tee -I$tee/public -I$tee/public/GP -I$m/trusted_mem -I$m/trusted_mem/ffa_v11
ccflags-y += -I$PWD/drivers/char/rpmb/drrpmb_gp/public
ccflags-y += -DMTK_ADAPTED=1 -DCONFIG_ARM_FFA_TRANSPORT=1
CFLAGS_ffa_v11/bus.o += -DMTK_ADAPTED_WA=1 -DCONFIG_ARM_FFA_SMCCC=1
CFLAGS_ffa_v11/driver.o += -DMTK_ADAPTED_WA=1 -DCONFIG_ARM_FFA_SMCCC=1
CFLAGS_ffa_v11/smccc.o += -DMTK_ADAPTED_WA=1 -DCONFIG_ARM_FFA_SMCCC=1
obj-m += mtk-mmc.o mtk-mmc-dbg.o cqhci.o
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
grep -qx CONFIG_ARM_FFA_TRANSPORT=m "$cfg"
for key in TRUSTONIC_TEE_SUPPORT TEE_PERF_SUPPORT DEVICE_MODULES_SCSI_UFS_MEDIATEK SCSI_UFS_MEDIATEK_DBG MTK_RPMB MTK_BLOCK_IO_TRACER MTK_ISE_MBOX MTK_ISE_LPM_SUPPORT DEVICE_MODULES_MMC_DEBUG DEVICE_MODULES_MMC_CQHCI DEVICE_MODULES_MMC_MTK_PRO MTK_AEE_FEATURE MTK_AEE_IPANIC MTK_DVFSRC; do
    grep -qx "CONFIG_$key=m" "$cfg"
    echo "ccflags-y += -DCONFIG_${key}_MODULE=1" >> "$out/Kbuild"
done
objects=(ffa_v11.o mcDrvModule-ffa.o teeperf.o rpmb-mtk.o mtk-mmc.o mtk-mmc-dbg.o cqhci.o rpmb.o ufs-mediatek-mod.o ufs-mediatek-dbg.o blocktag.o mtk-ise-mailbox.o ise_lpm.o mtk-dvfsrc.o)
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
awk '$3 ~ /\/ffa_v11$/ {print}' "$out/Module.symvers" > "$MALACHITE_EXPORTS/ffa.symvers"
test -s "$MALACHITE_EXPORTS/ffa.symvers"
awk '$3 ~ /\/mcDrvModule-ffa$/ {print}' "$out/Module.symvers" > "$MALACHITE_EXPORTS/mobicore.symvers"
awk '$3 ~ /\/blocktag$/ {print}' "$out/Module.symvers" > "$MALACHITE_EXPORTS/blocktag.symvers"
for sym in mtk_btag_mictx_get_data mtk_btag_mictx_register mtk_btag_mictx_unregister; do
    grep -w "$sym" "$MALACHITE_EXPORTS/blocktag.symvers"
done
awk '$3 ~ /\/mtk-dvfsrc$/ {print}' "$out/Module.symvers" > "$MALACHITE_EXPORTS/dvfsrc.symvers"
test -s "$MALACHITE_EXPORTS/dvfsrc.symvers"
modinfo -F softdep "$out/mtk-dvfsrc.ko" > "$MALACHITE_EXPORTS/dvfsrc.softdep"
for ko in "$out"/*.ko; do
    llvm-readelf -h "$ko" | grep AArch64
    llvm-readelf -SW "$ko" | grep __versions
    test "$(modinfo -F vermagic "$ko" | cut -d' ' -f1)" = "$(cat "$kernel/include/config/kernel.release")"
    echo "$(basename "$ko") depends on $(modinfo -F depends "$ko")"
done
python3 tools/malachite/drm/audit.py collect "$out"

# Independent comparison only. Keep the fully linked ISE control above intact.
# Use the vendor's stock non-ISE composition from drivers/ufs/vendor/Makefile.
alt="$MALACHITE_EXPORTS/standard"
mkdir "$alt"
cp drivers/ufs/ufs-mediatek-ise-dummy.c "$out/"
sed -i 's/ufs-mediatek-ise\.o$/ufs-mediatek-ise-dummy.o/;s/^obj-m += mtk-dvfsrc.o mtk-ise-mailbox.o ise_lpm.o$/obj-m += mtk-dvfsrc.o/' "$out/Kbuild"
grep -F 'ufs-mediatek-ise-dummy.o' "$out/Kbuild"
rm -f "$out/mtk-ise-mailbox.ko" "$out/ise_lpm.ko"
make -C "$kernel" ARCH=arm64 LLVM=1 -j3 M="$out" KBUILD_EXTRA_SYMBOLS="${providers[*]}" modules
MALACHITE_EXPORTS="$alt" python3 tools/malachite/drm/audit.py collect "$out"
