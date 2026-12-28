#!/bin/bash
# SPDX-License-Identifier: GPL-2.0
# Strict link only. Do not load the drivers or enable tracing.
set -euo pipefail
kernel=$(realpath "$1")
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
m=$PWD/drivers/misc/mediatek
cp drivers/mailbox/mtk-mbox-mailbox.c "$m"/{typec/mux/mux_switch,slbc/slbc,swpm/swpm_perf_arm_pmu,mminfra/mtk-mminfra-imax}.c "$out/"
cp "$m"/usb/usb_boost/usb_boost_{common,plat}.c "$out/"
cp "$m"/usb/usb_logger/u_logger{,_test_helper,_trace}.c "$out/"
cp drivers/memory/mediatek/{smpu,smpu-hook-v1}.c "$out/"
cp sound/soc/mediatek/common/mtk-afe-external.{c,h} "$out/"
mods=(mtk-afe-external smpu smpu-hook-v1 mtk-mbox-mailbox mux_switch mtk-swpm-perf-arm-pmu mtk_slbc mtk-mminfra-imax usb_boost usb_logger)
cat > "$out/Kbuild" <<EOF
LINUXINCLUDE := -I$PWD/include -I$PWD/include/uapi \$(LINUXINCLUDE)
ccflags-y += -I$m/include -I$m/include/mt-plat -I$m/typec/mux -I$m/typec/tcpc/inc -I$kernel/drivers/usb/typec
ccflags-y += -I$m/slbc -I$m/swpm/inc -I$m/iommu -I$m/cmdq/mailbox -I$m/smi -I$m/mtk-interconnect -I$PWD/include/soc/mediatek
ccflags-y += -I$m/mminfra -I$PWD/drivers/memory -I$PWD/drivers/iommu -I$m/vcp/include -I$m/vcp/rv
ccflags-y += -I$m/usb/usb_logger -I$m/usb/usb_boost -I$m/usb/usb_xhci -I$m/usb/usb_offload -I$PWD/drivers/usb/mtu3
ccflags-y += -I$kernel/sound/usb -I$kernel/drivers/usb/gadget/function -DCONFIG_DEVICE_MODULES_USB_MTU3_DUAL_ROLE=1
ccflags-y += -DCONFIG_INTERCONNECT_MTK=1 -DCONFIG_INTERCONNECT_MTK_EXTENSION_MODULE=1 -DCONFIG_DEVICE_MODULES_MTK_SMI_MODULE=1
obj-m := ${mods[*]/%/.o}
mtk-swpm-perf-arm-pmu-y := swpm_perf_arm_pmu.o
mtk_slbc-y := slbc.o
usb_boost-y := usb_boost_common.o usb_boost_plat.o
usb_logger-y := u_logger.o u_logger_test_helper.o
usb_logger-\$(CONFIG_TRACING) += u_logger_trace.o
EOF
for key in MTK_AEE_FEATURE MTK_AEE_AED MTK_SLBC MTK_SWPM_PERF_ARMV8_PMU MTK_USB_TYPEC_MUX MTK_USB_BOOST MTK_USB_LOGGER \
    DEVICE_MODULES_USB_XHCI_MTK DEVICE_MODULES_USB_MTU3 MTK_DVFSRC MTK_DVFSRC_HELPER MTK_CMDQ_MBOX_EXT; do
    grep -qx "CONFIG_$key=m" arch/arm64/configs/mgk_64_k612_defconfig
    echo "ccflags-y += -DCONFIG_${key}_MODULE=1" >> "$out/Kbuild"
done
providers=("$MALACHITE_EXPORTS"/{gpu,early,cmdq,ged,supply,dvfsrc,power,usb-host}.symvers)
make -C "$kernel" ARCH=arm64 LLVM=1 -j3 -k M="$out" KBUILD_EXTRA_SYMBOLS="${providers[*]}" modules
for name in "${mods[@]}"; do
    ko=$out/$name.ko
    llvm-readelf -h "$ko" | grep AArch64
    test "$(modinfo -F vermagic "$ko" | cut -d' ' -f1)" = "$(cat "$kernel/include/config/kernel.release")"
    echo "$name.ko depends on $(modinfo -F depends "$ko")"
done
# The reference SCP imports these AFE semaphore notifications.
modprobe --show-exports "$out/mtk-afe-external.ko" > "$out/afe.exports"
for symbol in register_3way_semaphore_notifier unregister_3way_semaphore_notifier; do
    grep -w "$symbol" "$out/afe.exports"
done
modinfo -F softdep "$out/mtk-afe-external.ko" | grep -Fx 'post: mediatek-drm'
modinfo -F depends "$out/smpu.ko" | tr ',' '\n' | tr '-' '_' | sort > "$out/smpu.deps"
grep -Fx emi_mpu "$out/smpu.deps"
grep -Fx aee_aed "$out/smpu.deps"
test "$(modinfo -F depends "$out/smpu-hook-v1.ko")" = smpu
modprobe --show-exports "$out/smpu.ko" | grep -w smpu_clear_md_violation
for pair in smpu:smpu mtk-mbox-mailbox:tinysys_mbox mux_switch:typec_mux_switch usb_logger:usb-logger usb_boost:usb-boost mtk-mminfra-imax:mminfra-imax; do
    strings "$out/${pair%:*}.ko" | grep -Fx "mediatek,${pair#*:}"
done
for client in usb_boost usb_logger; do
    modinfo -F depends "$out/$client.ko" | tr ',' '\n' | tr '-' '_' > "$out/$client.deps"
    grep -Fx mtu3 "$out/$client.deps"
    grep -Fx xhci_mtk_hcd_v2 "$out/$client.deps"
done
python3 tools/malachite/drm/audit.py collect "$out"
cp "$out/Module.symvers" "$MALACHITE_EXPORTS/peripherals.symvers"
