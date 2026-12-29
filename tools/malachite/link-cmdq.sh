#!/bin/bash
# SPDX-License-Identifier: GPL-2.0
set -euo pipefail
kernel=$(realpath "$1")
test -s "$kernel/Module.symvers"
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
m=$PWD/drivers/misc/mediatek
d=$PWD/drivers/gpu/drm/mediatek/mediatek_v2
cp "$m/cmdq/mailbox"/{cmdq-platform-mt6878,cmdq-util,mtk-cmdq-helper-ext,mtk-cmdq-mailbox-ext}.c "$out/"
cp "$m/mmp/src/mmprofile.c" "$d"/{mtk_sync,mtk_disp_notify}.c "$out/"
cp drivers/memory/mtk-smi.c "$m/smi/mtk-smi-dbg.c" drivers/leds/leds-mtk.c "$out/"
cp "$m/iommu/iommu-debug.c" "$m/sda/irq-dbg.c" drivers/soc/mediatek/mtk-mmdvfs.c "$out/"
cp "$m/mtk-interconnect/core.c" "$out/"
cat > "$out/Kbuild" <<EOF
LINUXINCLUDE := -I$PWD/include -I$PWD/include/uapi \$(LINUXINCLUDE)
ccflags-y += -I$PWD/include/soc/mediatek -I$PWD/drivers/soc/mediatek -I$kernel/drivers/iommu/arm/arm-smmu-v3 -I$kernel/kernel/irq -I$kernel/kernel
ccflags-y += -DCONFIG_MTK_MMDVFS_MODULE=1 -DCONFIG_MTK_IRQ_DBG_MODULE=1
ccflags-y += -I$PWD/drivers/memory -I$PWD/drivers/leds -I$PWD/drivers/clk/mediatek -I$m/mmdvfs
ccflags-y += -I$d -I$m/include -I$m/cmdq/mailbox -I$m/cmdq/virtio -I$m/cmdq -I$m/smi -I$m/mmp -I$m/mminfra -I$m/iommu
ccflags-y += -I$m/vcp/rv -I$m/vcp/rv_v2 -I$m/vcp/include -I$PWD/drivers/iommu -I$PWD/drivers/iommu/arm/arm-smmu-v3
ccflags-y += -DCONFIG_DEVICE_MODULES_MTK_SMI_MODULE=1 -DCONFIG_MTK_CMDQ_MBOX_EXT_MODULE=1 -DCONFIG_MMPROFILE_MODULE=1 -DCONFIG_MTK_MMPROFILE_SUPPORT=1 -DCMDQ_DCACHE_INVAL -DCMDQ_SECURE_SUPPORT -DCMDQ_SECURE_MTEE_SUPPORT -DCMDQ_SECURE_CPR_SUPPORT
CFLAGS_core.o += -I$m/mtk-interconnect -DCONFIG_INTERCONNECT_MTK=1 -DCONFIG_INTERCONNECT_MTK_EXTENSION_MODULE=1 -DCONFIG_INTERCONNECT_MTK_MMQOS_COMMON_MODULE=1
obj-m += mtk-icc-core.o
mtk-icc-core-y := core.o
obj-m += iommu-debug.o irq-dbg.o mtk-mmdvfs.o mtk-smi.o mtk-smi-dbg.o leds-mtk.o mtk-cmdq-drv-ext.o cmdq-platform-mt6878.o mmprofile.o mtk_sync.o mtk_disp_notify.o
mtk-cmdq-drv-ext-y := mtk-cmdq-mailbox-ext.o mtk-cmdq-helper-ext.o cmdq-util.o
EOF
symbols=("$MALACHITE_EXPORTS"/{gpu,early,ged}.symvers)
make -C "$kernel" ARCH=arm64 LLVM=1 -j3 -k M="$out" mtk-cmdq-drv-ext.o cmdq-platform-mt6878.o mmprofile.o mtk_sync.o mtk_disp_notify.o
llvm-nm -u -j "$out"/{mtk-cmdq-drv-ext,cmdq-platform-mt6878}.o | sort -u > "$out/imports"
awk '{print $2}' "$kernel/Module.symvers" "${symbols[@]}" | sort -u > "$out/providers"
echo "CMDQ imports outside ACK and linked providers"
comm -23 "$out/imports" "$out/providers"
make -C "$kernel" ARCH=arm64 LLVM=1 -j3 -k M="$out" KBUILD_EXTRA_SYMBOLS="${symbols[*]}" modules
for name in mtk-icc-core iommu-debug irq-dbg mtk-mmdvfs mtk-smi mtk-smi-dbg leds-mtk mtk-cmdq-drv-ext cmdq-platform-mt6878 mmprofile mtk_sync mtk_disp_notify; do
    ko=$out/$name.ko
    llvm-readelf -h "$ko" | grep AArch64
    llvm-readelf -SW "$ko" | grep __versions
    test "$(modinfo -F vermagic "$ko" | cut -d' ' -f1)" = "$(cat "$kernel/include/config/kernel.release")"
    echo "$name depends on $(modinfo -F depends "$ko")"
done
# Match the upstream device-module target and verify its actual consumer.
grep -F 'name = "mtk-cmdq-drv-ext"' "$m/cmdq/mailbox/BUILD.bazel"
modinfo -F depends "$out/cmdq-platform-mt6878.ko" | tr ',' '\n' | tr '-' '_' | grep -Fx mtk_cmdq_drv_ext
cp "$out/Module.symvers" "$MALACHITE_EXPORTS/cmdq.symvers"

if [[ -n ${MALACHITE_EXPORTS:-} ]]; then
    python3 tools/malachite/drm/audit.py collect "$out"
fi

# Keep the vendor serial and APDMA sources separate from the ACK drivers.
# The hub callbacks select the APDMA implementation. Neither board enables
# the physical hub, so do not introduce a platform driver for another SoC.
serial="$out/serial"
mkdir -p "$serial"
cp drivers/tty/serial/8250/8250_mtk.c drivers/dma/mediatek/mtk-uart-apdma.c "$serial/"
for key in SERIAL_8250 SERIAL_8250_DMA DMA_ENGINE DMA_VIRTUAL_CHANNELS; do
    grep -qx "CONFIG_$key=y" "$kernel/.config"
done
cat > "$serial/Kbuild" <<EOF
obj-m := mtk-uart-apdma.o 8250_mtk.o
ccflags-y += -I$PWD/drivers/tty/serial/8250 -I$kernel/drivers/tty/serial/8250
ccflags-y += -I$kernel/drivers/dma/mediatek
EOF
for key in DEVICE_MODULES_MTK_UART_APDMA DEVICE_MODULES_SERIAL_8250_MT6577 MTK_UARTHUB MTK_IRQ_DBG; do
    grep -qx "CONFIG_$key=m" arch/arm64/configs/mgk_64_k612_defconfig
    echo "ccflags-y += -DCONFIG_${key}_MODULE=1" >> "$serial/Kbuild"
done
make -C "$kernel" ARCH=arm64 LLVM=1 -j3 -k M="$serial" \
    KBUILD_EXTRA_SYMBOLS="$MALACHITE_EXPORTS/cmdq.symvers" modules
for pair in 8250_mtk:mt6577-uart mtk-uart-apdma:mt6985-uart-dma; do
    ko="$serial/${pair%:*}.ko"
    llvm-readelf -h "$ko" | grep AArch64
    llvm-readelf -SW "$ko" | grep __versions
    test "$(modinfo -F vermagic "$ko" | cut -d' ' -f1)" = "$(cat "$kernel/include/config/kernel.release")"
    modinfo -F alias "$ko" | grep -F "Cmediatek,${pair#*:}"
    echo "${pair%:*} depends on $(modinfo -F depends "$ko")"
done
python3 tools/malachite/drm/audit.py collect "$serial"
