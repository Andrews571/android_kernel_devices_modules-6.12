#!/bin/bash
# SPDX-License-Identifier: GPL-2.0
# Isolated build checks only. Never load or mix these two charger class ABIs.
set -euo pipefail
kernel=$(realpath "$1")
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
rev=034b70b1cbe1bb56f134bcb9d462daaec89aec7b
git init -q "$work"
git -C "$work" remote add origin https://github.com/mt6878-devs/android_kernel_device_modules.git
git -C "$work" fetch -q --depth=1 --filter=blob:none origin "$rev"
git -C "$work" checkout -q "$rev" -- drivers/thermal/xiaomi drivers/misc/mediatek/elliptic  drivers/power/supply \
    drivers/misc/mediatek/power_throttling include/linux/hardware_info.h drivers/gpu/drm/mediatek/mediatek_v2/mi_disp/mi_disp_notifier.h
git -C "$work" apply --whitespace=error "$PWD/tools/malachite/xiaomi-power.patch"
b="$work/drivers/power/supply"
m="$PWD/drivers/misc/mediatek"
tc="$m/typec/tcpc"
ln -s "$m/typec" "$work/drivers/misc/mediatek/typec"
git -C "$work" apply "$PWD/tools/malachite/mi-thermal-612.patch" "$PWD/tools/malachite/elliptic-612.patch"
th="$work/drivers/thermal/xiaomi"
el="$work/drivers/misc/mediatek/elliptic"
cat > "$th/Kbuild" <<EOF
LINUXINCLUDE := -I$work/include -I$PWD/include -I$PWD/include/uapi \$(LINUXINCLUDE)
ccflags-y += -I$tc -I$tc/inc -I$m/include -I$m/include/mt-plat -I$m/power_throttling -I$b
ccflags-y += -DCONFIG_MI_DISP_NOTIFIER_MODULE=1 -DCONFIG_MI_THERMAL_MULTI_CHARGE=1 -DCONFIG_MTK_CHARGER_MODULE=1
ccflags-y += -DCONFIG_TCPC_CLASS_MODULE=1 -DCONFIG_USB_POWER_DELIVERY_MODULE=1 -DCONFIG_XM_SINGLE_PD_MANAGER_MODULE=1
obj-m += mi_thermal_interface.o
EOF
cat > "$el/Kbuild" <<EOF
LINUXINCLUDE := -I$PWD/include -I$PWD/include/uapi \$(LINUXINCLUDE)
ccflags-y += -I$el -I$m/include -I$m/include/mt-plat -I$m/scp/include -I$m/scp/rv
ccflags-y += -I$m/audio_ipi/include -I$m/audio_ipi/common -I$m/adsp/include -I$m/sensor/2.0/core
ccflags-y += -DLINUX_5X -DCONFIG_MTK_TINYSYS_SCP_SUPPORT_MODULE=1 -DCONFIG_MTK_AUDIO_IPI_MODULE=1
obj-m += elliptic-ultrasound.o
elliptic-ultrasound-y := elliptic.o elliptic_mixer_controls.o io_modules/mtk/elliptic_data_mtk_io.o elliptic_sysfs.o
EOF
failed=0
for pair in "$th:mi_thermal_interface" "$el:elliptic-ultrasound"; do
    dir=${pair%:*}
    mod=${pair#*:}
    make -s -C "$kernel" ARCH=arm64 LLVM=1 -k -j4 M="$dir" "$mod.o" || { failed=1; continue; }
    llvm-readelf -h "$dir/$mod.o" | grep AArch64
    llvm-nm -j -u "$dir/$mod.o" | sort -u > "$work/imports"
    awk '{print $2}' "$kernel/Module.symvers" | sort -u > "$work/ack"
    echo "Non-ACK imports for $mod"
    comm -23 "$work/imports" "$work/ack"
done
exit "$failed"
