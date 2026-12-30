#!/bin/bash
# SPDX-License-Identifier: GPL-2.0
set -euo pipefail
kernel=$(realpath "$1")
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
sys="$out/system"
mkdir "$sys"
cp -r "$kernel"/net/{rfkill,bluetooth} "$sys/"
cp "$kernel/lib/crypto/arc4.c" "$sys/"
echo 'obj-m := rfkill/ bluetooth/ libarc4.o
libarc4-y := arc4.o' > "$sys/Kbuild"
make -s -C "$kernel" ARCH=arm64 LLVM=1 -j4 M="$sys" CONFIG_BT_RFCOMM=n CONFIG_BT_HIDP=n modules
cp "$sys/rfkill/rfkill.ko" "$sys/bluetooth/bluetooth.ko" "$sys/"
providers=()
if [[ $2 == --strict ]]; then
    python3 tools/malachite/drm/audit.py collect "$sys"
    providers=("$MALACHITE_EXPORTS"/{gpu,early,cmdq,ged,supply,dvfsrc,power,panel,drm,thermal,modem,peripherals,ffa,mobicore,iommu,mmqos,charging,vendor,media,isp,clients,xm-auth,cpufreq,blocktag}.symvers)
fi
top="$out/vendor/mediatek/kernel_modules"
mkdir -p "$top"
git init -q "$top"
rev=ce0e09550e0952ede49a10b602aa0198f52d625f
git -C "$top" fetch -q --no-tags --depth=1 https://github.com/mt6878-devs/android_vendor_mediatek_kernel_modules.git "$rev"
git -C "$top" checkout -q "$rev" -- connectivity/{conninfra,connfem,wlan/adaptor,bt/mt66xx,fmradio,gps}
cp -r "$kernel"/net/{wireless,mac80211} "$out/"
conn=vendor/mediatek/kernel_modules/connectivity
cp include/linux/soc/mediatek/mtk_sip_svc.h "$out/malachite_sip.h"
cp tools/malachite/board-compat/*.c "$out/"
cp "$kernel/drivers/dma-buf/sync_debug.h" "$out/"
# Use the pinned ACK's timeline and fence lifetime rules. The Xiaomi device
# has no debugfs registry, deadline ioctl or tracepoint of its own.
sed -e '/^#define CREATE_TRACE_POINTS/d' -e '/^#include "sync_trace.h"/d' \
    -e '/sync_timeline_debug_.*(obj);/d' -e '/trace_sync_timeline(obj);/d' \
    -e '/^static int sw_sync_ioctl_get_deadline(/,/^}/d' \
    -e '/case SW_SYNC_GET_DEADLINE:/,+1d' \
    -e 's/return "sw_sync";/return "mi_sw_sync";/' \
    -e '/const struct file_operations sw_sync_debugfs_fops = {/a\    .owner = THIS_MODULE,' \
    "$kernel/drivers/dma-buf/sw_sync.c" > "$out/timeline.inc"
cat > "$out/Kbuild" <<EOF
subdir-ccflags-y += -I$out -I$PWD/include -I$PWD/include/uapi -I$PWD/drivers/misc/mediatek/include -I$PWD/drivers/misc/mediatek/include/mt-plat
subdir-ccflags-y += -DCONFIG_CFG80211_MODULE=1 -DCONFIG_MAC80211_MODULE=1 -DCONFIG_MAC80211_RC_MINSTREL=1 -DCONFIG_MAC80211_RC_DEFAULT='"minstrel_ht"'
subdir-ccflags-y += -DCONFIG_CFG80211_DEFAULT_PS=1 -DCONFIG_CFG80211_REQUIRE_SIGNED_REGDB=1 -DCONFIG_CFG80211_USE_KERNEL_REGDB_KEYS=1
obj-m := lb.o perf_helper.o xiaomi_wifi_gpio.o cpumaxfreq.o mi_sw_sync.o wireless/ mac80211/
EOF
if [[ $2 == --strict ]]; then
cat >> "$out/Kbuild" <<EOF
obj-m += $conn/conninfra/ $conn/wlan/adaptor/ $conn/bt/mt66xx/6878/ $conn/fmradio/Build/connac2x/ $conn/gps/data_link/plat/v051/
EOF
fi
python3 tools/malachite/radio-port.py "$top/connectivity"
# Select the board features for conninfra only. The base ACK is generic.
for opt in MTK_ECCCI_DRIVER MTK_AEE_FEATURE DEVICE_MODULES_DRM_MEDIATEK DEVAPC_MT6878; do
    grep -qx "CONFIG_$opt=m" arch/arm64/configs/mgk_64_k612_defconfig
done
cat >> "$top/connectivity/conninfra/Kbuild" <<EOF

ccflags-y += -I$PWD/drivers/soc/mediatek/devapc -I$PWD/drivers/misc/mediatek/ccci_util
ccflags-y += -DCONFIG_MTK_ECCCI_DRIVER_MODULE=1 -DCONFIG_MTK_AEE_FEATURE_MODULE=1
ccflags-y += -DCONFIG_DEVICE_MODULES_DRM_MEDIATEK_MODULE=1 -DCONFIG_DEVICE_MODULES_MTK_DEVAPC_MODULE=1
EOF
if [[ $2 == --objects ]]; then
    echo "obj-m += $conn/conninfra/" >> "$out/Kbuild"
    make -s -C "$kernel" ARCH=arm64 LLVM=1 -j4 -k M="$out" DEVICE_MODULES_PATH="$PWD" TOP="$out" CONFIG_ARCH_MEDIATEK=y CONFIG_MTK_COMBO_CHIP_CONSYS_6878=y CONFIG_MTK_PLATFORM=mt6878 "$conn/conninfra/conninfra.o"
    llvm-nm -u "$top/connectivity/conninfra/conninfra.o" | awk '{print $NF}' | sort > "$out/imports"
    awk '{print $2}' "$kernel/Module.symvers" | sort > "$out/ack"
    comm -23 "$out/imports" "$out/ack"
    sed -i '$d' "$out/Kbuild"
fi
make -s -C "$kernel" ARCH=arm64 LLVM=1 -j4 -k M="$out" KBUILD_EXTRA_SYMBOLS="${providers[*]}" DEVICE_MODULES_PATH="$PWD" TOP="$out" TARGET_BUILD_VARIANT=user CONFIG_ARCH_MEDIATEK=y \
    CONFIG_CFG80211=m CONFIG_MAC80211=m CONFIG_MAC80211_RC_MINSTREL=y CONFIG_CFG80211_USE_KERNEL_REGDB_KEYS=y CONFIG_CFG80211_REQUIRE_SIGNED_REGDB=y \
    CONFIG_MTK_COMBO_CHIP_CONSYS_6878=y CONFIG_MTK_GPS_SUPPORT=y CONFIG_MTK_PLATFORM=mt6878 CONFIG_MTK_FM_CHIP=MT6635_FM CONNAC_VER=2_0 modules
cat "$out/modules.order"
if [[ $2 == --objects ]]; then exit 0; fi
mods=(lb perf_helper xiaomi_wifi_gpio cpumaxfreq mi_sw_sync cfg80211 mac80211 conninfra wmt_chrdev_wifi_connac2 bt_drv_6878 fmradio_drv_connac2x gps_drv_dl_v051)
for mod in "${mods[@]}"; do
    ko=$(find "$out" -type f -name "$mod.ko")
    test -f "$ko"
    llvm-readelf -h "$ko" | grep AArch64
    test "$(modinfo -F vermagic "$ko" | cut -d' ' -f1)" = "$(cat "$kernel/include/config/kernel.release")"
    echo "$mod.ko depends on $(modinfo -F depends "$ko")"
    if [[ $ko != "$out/$mod.ko" ]]; then cp "$ko" "$out/"; fi
done
python3 tools/malachite/drm/audit.py collect "$out"
cp "$out/Module.symvers" "$MALACHITE_EXPORTS/radio.symvers"
bash tools/malachite/check-wlan.sh "$kernel" --strict
